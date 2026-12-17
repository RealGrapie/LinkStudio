"""Video pipeline: one capture thread feeds the preview and the MKV recorder."""
from __future__ import annotations

import collections
import os
import threading
import time
from dataclasses import dataclass

import av
from PySide6.QtCore import QObject, QSize, Signal
from PySide6.QtMultimedia import QVideoFrame, QVideoFrameFormat, QVideoSink

from .ffcapture import CaptureError, DshowCapture, h264_is_keyframe
from .recorder import MkvRecorder

PF = QVideoFrameFormat.PixelFormat
PIXFMT = {
    'yuv420p': PF.Format_YUV420P, 'yuvj420p': PF.Format_YUV420P,
    'yuv422p': PF.Format_YUV422P, 'yuvj422p': PF.Format_YUV422P,
    'nv12': PF.Format_NV12,
}


@dataclass
class CaptureConfig:
    video: str
    audio: str | None
    width: int
    height: int
    fps: float
    codec: str = 'h264'
    hwdecode: bool = True


def make_decoder(codec: str, hw: bool):
    if codec == 'h264' and hw:
        try:
            from av.codec.hwaccel import HWAccel
            return av.CodecContext.create('h264', 'r', hwaccel=HWAccel('d3d11va', allow_software_fallback=True))
        except Exception:
            pass
    dec = av.CodecContext.create(codec if codec != 'raw' else 'rawvideo', 'r')
    dec.thread_type = 'SLICE'       # frame threads would hold back one frame per CPU core
    return dec


def to_video_frame(frame: av.VideoFrame) -> QVideoFrame:
    name = frame.format.name
    if name not in PIXFMT:
        frame = frame.reformat(format='yuv420p')
        name = 'yuv420p'
    fmt = QVideoFrameFormat(QSize(frame.width, frame.height), PIXFMT[name])
    full = name.startswith('yuvj') or getattr(frame, 'color_range', 0) == 2
    fmt.setColorRange(QVideoFrameFormat.ColorRange.ColorRange_Full if full else QVideoFrameFormat.ColorRange.ColorRange_Video)
    fmt.setColorSpace(QVideoFrameFormat.ColorSpace.ColorSpace_BT601)
    vf = QVideoFrame(fmt)
    if not vf.map(QVideoFrame.MapMode.WriteOnly):
        return QVideoFrame()
    try:
        for i, plane in enumerate(frame.planes):
            dst = vf.bits(i)
            dstride = vf.bytesPerLine(i)
            src = memoryview(plane)
            sstride = plane.line_size
            rows = min(plane.height, len(dst) // dstride if dstride else 0)
            if dstride == sstride:
                n = min(len(dst), sstride * rows, len(src))
                dst[:n] = src[:n]
            else:
                w = min(dstride, sstride)
                for r in range(rows):
                    dst[r * dstride:r * dstride + w] = src[r * sstride:r * sstride + w]
    finally:
        vf.unmap()
    return vf


class CaptureWorker(QObject):
    opened = Signal('QVariantMap')            # stream info
    closed = Signal(str, int)                 # '' or error text, generation
    recordingStarted = Signal(str)
    recordingStopped = Signal(str, bool)      # path, ok
    recordStats = Signal(float, float)        # seconds, megabytes (whole recording, all parts)
    recordingPart = Signal(str, str)          # finished part, new part (long recordings are split)
    audioLevel = Signal(float)
    snapshot = Signal(object)                 # a fresh QVideoFrame asked for with request_snapshot()

    def __init__(self):
        super().__init__()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._sinks: tuple[QVideoSink, ...] = ()
        self._lock = threading.Lock()
        self._rec: MkvRecorder | None = None
        self._rec_request: tuple | None = None
        self._rec_stop = False
        self._paused = False
        self._want_shot = False
        self.last_rec_ok = False          # the last recording was closed properly
        self.split_seconds = 0            # > 0: start a new file at the first keyframe after this long
        self._done_sec = 0.0              # length of the parts already written
        self._done_mb = 0.0
        self._part = 1
        self.muted = False
        self.preview = True
        self.remote_feed = None     # remote.VideoFeed while the phone remote may show the picture
        self.last_frame: QVideoFrame | None = None
        self.cfg: CaptureConfig | None = None
        self.info: dict = {}
        self.gen = 0

    def add_sink(self, sink: QVideoSink):
        if sink not in self._sinks:
            self._sinks = self._sinks + (sink,)
        if self.last_frame is not None:
            sink.setVideoFrame(self.last_frame)

    def remove_sink(self, sink: QVideoSink):
        self._sinks = tuple(s for s in self._sinks if s is not sink)

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def recording(self) -> bool:
        return self._rec is not None or self._rec_request is not None

    def start(self, cfg: CaptureConfig):
        self.stop()
        self.cfg = cfg
        self.gen += 1
        # nothing asked of an earlier stream may reach this one (a record request made while the camera was busy)
        self._drop_requests()
        self.last_frame = None
        # every thread has its own stop flag: one stuck in the driver must not come back to life
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(cfg, self.gen, self._stop), name='capture', daemon=True)
        self._thread.start()

    def stop(self):
        if self._thread:
            self._stop.set()
            self._thread.join(5)
            self._thread = None

    def _drop_requests(self):
        self._rec_request = None
        self._rec_stop = self._want_shot = False

    def start_recording(self, path: str, audio_codec: str):
        self._paused = self._rec_stop = False
        self._rec_request = (path, audio_codec)

    def set_paused(self, on: bool):
        with self._lock:
            self._paused = on           # also kept for a recorder that is not there yet
            if self._rec:
                self._rec.set_paused(on)

    def _use_recorder(self, rec: MkvRecorder):
        with self._lock:
            if self._paused:
                rec.set_paused(True)
            self._rec = rec

    def request_snapshot(self):
        """Decode the current picture even though nobody watches the preview; it comes with the snapshot signal."""
        self._want_shot = True

    def stop_recording(self):
        self._rec_stop = True

    # ---------------------------------------------------------------- thread
    def _run(self, cfg: CaptureConfig, gen: int, stop: threading.Event):
        cap = DshowCapture(cfg.video, cfg.audio, cfg.width, cfg.height, cfg.fps, cfg.codec)
        try:
            cap.open()
        except CaptureError as e:
            if cfg.audio:
                # microphone busy or gone: keep the picture at least
                cap = DshowCapture(cfg.video, None, cfg.width, cfg.height, cfg.fps, cfg.codec)
                try:
                    cap.open()
                except CaptureError as e2:
                    self.closed.emit(str(e2), gen)
                    return
            else:
                self.closed.emit(str(e), gen)
                return
        vs, aus = cap.video_stream, cap.audio_stream
        if vs is None:
            cap.close()
            self.closed.emit('no video stream', gen)
            return
        self.info = {'codec': vs.codec, 'width': vs.width, 'height': vs.height, 'fps': cfg.fps,
                     'audio': bool(aus), 'audioRate': aus.sample_rate if aus else 0}
        self.opened.emit(dict(self.info))
        dec = make_decoder(vs.codec, cfg.hwdecode)
        gop: list[tuple[bytes, int, bool]] = []
        in_sync = True          # the decoder has seen every packet since the last keyframe
        abuf: collections.deque = collections.deque(maxlen=400)
        error = ''
        last_stats = 0.0
        level_t = 0.0
        try:
            while not stop.is_set():
                try:
                    r = cap.read()
                except CaptureError as e:
                    error = str(e) or 'device lost'
                    break
                if r is None:
                    time.sleep(0.002)
                    continue
                si, data, pts = r
                if si == vs.index:
                    key = vs.codec != 'h264' or h264_is_keyframe(data)
                    if key:
                        gop.clear()
                    if len(gop) < 600:
                        gop.append((data, pts, key))
                    self._handle_recording(vs, aus, gop, abuf)
                    rec = self._rec
                    if rec and key and self.split_seconds and rec.t0 is not None and not rec.paused \
                            and rec.seconds(pts) >= self.split_seconds:
                        rec = self._next_part(vs, aus, rec, pts)
                    if rec:
                        try:
                            rec.write_video(data, pts, key)
                        except Exception as e:
                            self._finish_recording(False, str(e))
                        now = time.monotonic()
                        if now - last_stats > 0.5 and rec.t0 is not None:
                            last_stats = now
                            self.recordStats.emit(self._done_sec + rec.seconds(pts),
                                                  self._done_mb + rec.bytes / 1e6)
                    feed = self.remote_feed
                    to_feed = feed if feed is not None and feed.viewers > 0 else None
                    if self.preview or self.last_frame is None or to_feed or self._want_shot:
                        if in_sync or key:
                            packets = [data]
                        elif len(gop) < 600:
                            # packets were skipped while nobody looked: catch up from the keyframe, else the
                            # picture stays broken until the next one
                            dec.flush_buffers()
                            packets = [d for d, _, _ in gop]
                        else:
                            continue
                        in_sync = True
                        self._decode(dec, packets, to_feed)
                    else:
                        in_sync = False
                elif aus and si == aus.index:
                    abuf.append((data, pts))
                    rec = self._rec
                    if rec:
                        try:
                            rec.write_audio(data, pts, self.muted)
                        except Exception:
                            pass
                    now = time.monotonic()
                    if now - level_t > 0.08:
                        level_t = now
                        self.audioLevel.emit(0.0 if self.muted else _peak(data))
        finally:
            if self._rec:
                self._finish_recording(True)
            if gen == self.gen:
                self._drop_requests()
            cap.close()
            self.closed.emit(error, gen)

    def _handle_recording(self, vs, aus, gop, abuf):
        if self._rec_stop and self._rec is None:        # stopped before the first frame was written
            self._rec_stop = False
            if self._rec_request:
                self._rec_request = None
                self.recordingStopped.emit('', True)
        if self._rec_request and gop and gop[0][2]:
            path, acodec = self._rec_request
            self._rec_request = None
            try:
                rec = self._new_recorder(vs, aus, path, acodec)
                self._done_sec = self._done_mb = 0.0
                self._part = 1
                self._first_path = path
                # start from the last keyframe, so the press itself is in the file
                start = gop[0][1]
                for d, p, k in gop[:-1]:
                    rec.write_video(d, p, k)
                for d, p in list(abuf):
                    if p >= start:
                        rec.write_audio(d, p, self.muted)
                self._use_recorder(rec)
                self.recordingStarted.emit(path)
            except Exception as e:
                self.recordingStopped.emit(path, False)
                print('record start failed:', e)
        if self._rec_stop:
            self._rec_stop = False
            if self._rec:
                self._finish_recording(True)

    def _new_recorder(self, vs, aus, path, acodec):
        rec = MkvRecorder(path, vs.codec, vs.width, vs.height, self.cfg.fps,
                          aus.sample_rate if aus else 0, aus.layout if aus else '', acodec)
        rec.acodec_name = acodec
        return rec

    def _next_part(self, vs, aus, rec, pts):
        """Close the current file at this keyframe and go on in a new one: "name 2.mkv", "name 3.mkv"..."""
        base, ext = os.path.splitext(self._first_path)
        self._part += 1
        path = f'{base} {self._part}{ext}'
        try:
            new = self._new_recorder(vs, aus, path, rec.acodec_name)
        except Exception as e:
            print('next part failed:', e)
            return rec
        self._done_sec += rec.seconds(pts)
        self._done_mb += rec.bytes / 1e6
        self._use_recorder(new)
        try:
            rec.close()
        except Exception as e:
            print('part close failed:', e)
        self.recordingPart.emit(rec.path, path)
        return new

    def _finish_recording(self, ok: bool, err: str = ''):
        with self._lock:
            rec, self._rec = self._rec, None
        if rec is None:
            return
        try:
            rec.close()
        except Exception:
            ok = False
        self.last_rec_ok = ok
        self.recordingStopped.emit(rec.path, ok)

    def _decode(self, dec, packets: list[bytes], feed=None):
        frames = []
        for data in packets:
            try:
                frames = dec.decode(av.Packet(data)) or frames
            except Exception:
                continue
        if not frames:
            return
        if feed is not None:
            feed.push(frames[-1])
        if not (self.preview or self.last_frame is None or self._want_shot):
            return
        vf = to_video_frame(frames[-1])
        if not vf.isValid():
            return
        self.last_frame = vf
        if self._want_shot:
            self._want_shot = False
            self.snapshot.emit(vf)
        if self.preview:
            for sink in self._sinks:
                sink.setVideoFrame(vf)


def _peak(data: bytes) -> float:
    if len(data) < 4:
        return 0.0
    mv = memoryview(data).cast('h')
    step = max(1, len(mv) // 256)
    peak = max(abs(mv[i]) for i in range(0, len(mv), step))
    return min(1.0, peak / 32768)
