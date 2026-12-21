"""Phone remote: a small HTTP server on the local network. The page (remote_page.py) polls /api/state and posts
commands to /api/cmd; every request carries the secret token from the QR code."""
from __future__ import annotations

import hmac
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, Signal
from PySide6.QtGui import QImage
from PySide6.QtNetwork import QAbstractSocket, QNetworkInterface

from .remote_page import PAGE

PORT = 8360
VIDEO_WIDTH = 1280      # the phone gets at most 1280 px wide (enough for a phone screen, keeps Wi-Fi traffic sane)
VIDEO_FPS = 30
VIDEO_QUALITY = 70
MAX_VIEWERS = 3
_VIRTUAL = ('vethernet', 'virtual', 'vmware', 'hyper-v', 'wsl', 'loopback', 'bluetooth', 'tap', 'tun', 'wintun',
            'tailscale', 'zerotier', 'radmin', 'hamachi', 'npcap')


def lan_address() -> str:
    """The PC's address on the home network (prefers 192.168.x on a real adapter)."""
    best = None
    for iface in QNetworkInterface.allInterfaces():
        flags = iface.flags()
        if not (flags & QNetworkInterface.InterfaceFlag.IsUp and flags & QNetworkInterface.InterfaceFlag.IsRunning):
            continue
        if flags & QNetworkInterface.InterfaceFlag.IsLoopBack:
            continue
        name = (iface.humanReadableName() + ' ' + iface.name()).lower()
        virtual = any(v in name for v in _VIRTUAL)
        for entry in iface.addressEntries():
            ip = entry.ip()
            if ip.protocol() != QAbstractSocket.NetworkLayerProtocol.IPv4Protocol:
                continue
            s = ip.toString()
            a, b = (int(x) for x in s.split('.')[:2])
            rank = 0 if (a, b) == (192, 168) else 1 if a == 10 else 2 if a == 172 and 16 <= b <= 31 else 9
            rank += 10 if virtual else 0
            if best is None or rank < best[0]:
                best = (rank, s)
    return best[1] if best else '127.0.0.1'


class VideoFeed:
    """Latest camera frame -> JPEG for the phones watching (MJPEG over HTTP). The capture thread only drops the
    newest decoded frame here; scaling and JPEG run on this feed's own thread, and old frames are skipped."""

    def __init__(self):
        self.viewers = 0
        self.live = False           # the app's preview is on (the phone shows nothing otherwise)
        self._frame = None
        self._jpeg = b''
        self._seq = 0
        self._cv = threading.Condition()
        self._thread: threading.Thread | None = None
        self._stop = False

    def push(self, frame):
        with self._cv:
            self._frame = frame
            self._cv.notify_all()

    def _encode_loop(self):
        last = 0.0
        while True:
            with self._cv:
                while not self._stop and (self._frame is None or self.viewers == 0):
                    self._cv.wait(1.0)
                    if self.viewers == 0 and not self._stop:
                        self._thread = None
                        return
                if self._stop:
                    self._thread = None
                    return
                frame, self._frame = self._frame, None
            wait = 1 / VIDEO_FPS - (time.monotonic() - last)
            if wait > 0:
                time.sleep(wait)
            last = time.monotonic()
            try:
                w = min(VIDEO_WIDTH, frame.width) & ~1
                h = round(frame.height * w / frame.width) & ~1
                rgb = frame.reformat(width=w, height=h, format='rgb24')
                plane = rgb.planes[0]
                img = QImage(bytes(plane), w, h, plane.line_size, QImage.Format.Format_RGB888)
                ba = QByteArray()
                buf = QBuffer(ba)
                buf.open(QIODevice.OpenModeFlag.WriteOnly)
                img.save(buf, 'JPG', VIDEO_QUALITY)
                data = bytes(ba.data())
            except Exception as e:
                print('remote video:', e)
                continue
            with self._cv:
                self._jpeg = data
                self._seq += 1
                self._cv.notify_all()

    def watch(self):
        """Generator of JPEG frames for one viewer; ends when the preview closes or the feed stops."""
        with self._cv:
            if self.viewers >= MAX_VIEWERS:
                return
            self.viewers += 1
            self._stop = False
            if self._thread is None:
                self._thread = threading.Thread(target=self._encode_loop, name='remote-video', daemon=True)
                self._thread.start()
        try:
            seen = self._seq
            while True:
                with self._cv:
                    while self._seq == seen and not self._stop and self.live:
                        self._cv.wait(0.5)
                    if self._stop or not self.live:
                        return
                    seen, data = self._seq, self._jpeg
                yield data
        finally:
            with self._cv:
                self.viewers -= 1
                self._cv.notify_all()

    def stop(self):
        with self._cv:
            self._stop = True
            self._frame = None
            self._cv.notify_all()


class _Server(ThreadingHTTPServer):
    allow_reuse_address = False     # on Windows it would share a port another program already listens on
    daemon_threads = True


class Remote(QObject):
    command = Signal('QVariantMap')     # emitted from the server thread, handled on the main thread

    def __init__(self):
        super().__init__()
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._state = b'{}'
        self._lock = threading.Lock()
        self.token = ''
        self.port = 0
        self.video = VideoFeed()

    @property
    def running(self) -> bool:
        return self._server is not None

    def url(self) -> str:
        return f'http://{lan_address()}:{self.port}/?t={self.token}' if self.running else ''

    def set_state(self, state: dict):
        data = json.dumps(state, ensure_ascii=False).encode('utf-8')
        with self._lock:
            self._state = data

    def start(self, token: str, port: int = PORT) -> bool:
        self.stop()
        self.token = token
        remote = self

        class Handler(BaseHTTPRequestHandler):
            timeout = 10            # a phone that vanished must not hold its video slot for minutes

            def log_message(self, *a):
                pass

            def _ok_token(self, q):
                t = (q.get('t') or [''])[0]
                return bool(t) and hmac.compare_digest(t.encode(), remote.token.encode())

            def _send(self, code, body=b'', ctype='application/json; charset=utf-8'):
                self.send_response(code)
                self.send_header('Content-Type', ctype)
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                if body:
                    self.wfile.write(body)

            def do_GET(self):
                u = urlparse(self.path)
                q = parse_qs(u.query)
                if u.path == '/':
                    # the page itself carries no secrets; it reads the token from its own address
                    self._send(200, PAGE.encode('utf-8'), 'text/html; charset=utf-8')
                elif u.path == '/api/state':
                    if not self._ok_token(q):
                        return self._send(403, b'{"error":"token"}')
                    with remote._lock:
                        body = remote._state
                    self._send(200, body)
                elif u.path == '/api/video':
                    if not self._ok_token(q):
                        return self._send(403, b'{"error":"token"}')
                    self._stream()
                else:
                    self._send(404)

            def _stream(self):
                if not remote.video.live:
                    return self._send(204)
                self.send_response(200)
                self.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=frame')
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                try:
                    for jpg in remote.video.watch():
                        self.wfile.write(b'--frame\r\nContent-Type: image/jpeg\r\nContent-Length: '
                                         + str(len(jpg)).encode() + b'\r\n\r\n' + jpg + b'\r\n')
                        self.wfile.flush()
                except OSError:
                    pass            # the phone closed the stream
                self.close_connection = True

            def do_POST(self):
                u = urlparse(self.path)
                if u.path != '/api/cmd' or not self._ok_token(parse_qs(u.query)):
                    return self._send(403, b'{"error":"token"}')
                try:
                    n = max(0, min(int(self.headers.get('Content-Length') or 0), 4096))
                    cmd = json.loads(self.rfile.read(n) or b'{}')
                except ValueError:
                    return self._send(400)
                if isinstance(cmd, dict) and isinstance(cmd.get('cmd'), str):
                    remote.command.emit(cmd)
                self._send(204)

        for p in range(port, port + 10):
            try:
                self._server = _Server(('0.0.0.0', p), Handler)
                break
            except OSError:
                continue
        if self._server is None:
            return False
        self.video._stop = False
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, name='remote', daemon=True)
        self._thread.start()
        return True

    def stop(self):
        self.video.stop()
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
            self._thread = None
