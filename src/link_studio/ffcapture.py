"""DirectShow capture through the FFmpeg libraries bundled with PyAV.

PyAV cannot ask the dshow demuxer for a compressed codec (``-vcodec h264``), because
``AVFormatContext.video_codec_id`` is not an AVOption.  This module opens the demuxer
itself through ctypes, sets that field, and hands out raw packets.  The field offset is
found at runtime (relative to ``probesize``) and the result is verified after opening,
so a layout change falls back to the camera's default format instead of crashing.
"""
from __future__ import annotations

import ctypes
import glob
import os
import re
from ctypes import POINTER, byref, c_char_p, c_int, c_int64, c_void_p
from dataclasses import dataclass

import av

AV_CODEC_ID_H264 = 27
AV_CODEC_ID_MJPEG = 7
AVERROR_EAGAIN = -11
AVMEDIA_TYPE_VIDEO = 0
AVMEDIA_TYPE_AUDIO = 1

_libs = None


def _load():
    global _libs
    if _libs:
        return _libs
    loaded = _loaded_modules()   # `import av` already loaded them, wherever a build put them

    def lib(name):
        hits = [p for p in loaded if os.path.basename(p).lower().startswith(name + '-')]
        if not hits:
            base = os.path.join(os.path.dirname(av.__file__), os.pardir, 'av.libs')
            hits = glob.glob(os.path.join(base, name + '-*.dll'))
        if not hits:
            raise OSError(f'{name} DLL not found')
        return ctypes.CDLL(hits[0])

    fmt, dev, util, codec = lib('avformat'), lib('avdevice'), lib('avutil'), lib('avcodec')
    dev.avdevice_register_all()
    fmt.avformat_alloc_context.restype = c_void_p
    fmt.av_find_input_format.restype = c_void_p
    fmt.av_find_input_format.argtypes = [c_char_p]
    fmt.avformat_open_input.argtypes = [POINTER(c_void_p), c_char_p, c_void_p, POINTER(c_void_p)]
    fmt.avformat_close_input.argtypes = [POINTER(c_void_p)]
    fmt.av_read_frame.argtypes = [c_void_p, c_void_p]
    util.av_opt_set_int.argtypes = [c_void_p, c_char_p, c_int64, c_int]
    util.av_opt_set.argtypes = [c_void_p, c_char_p, c_char_p, c_int]
    util.av_opt_get_int.argtypes = [c_void_p, c_char_p, c_int, POINTER(c_int64)]
    util.av_opt_get.argtypes = [c_void_p, c_char_p, c_int, POINTER(c_void_p)]
    util.av_dict_set.argtypes = [POINTER(c_void_p), c_char_p, c_char_p, c_int]
    util.av_dict_free.argtypes = [POINTER(c_void_p)]
    util.av_free.argtypes = [c_void_p]
    util.av_strerror.argtypes = [c_int, c_char_p, ctypes.c_size_t]
    codec.av_packet_alloc.restype = c_void_p
    codec.av_packet_free.argtypes = [POINTER(c_void_p)]
    codec.av_packet_unref.argtypes = [c_void_p]
    codec.avcodec_alloc_context3.restype = c_void_p
    codec.avcodec_alloc_context3.argtypes = [c_void_p]
    codec.avcodec_free_context.argtypes = [POINTER(c_void_p)]
    codec.avcodec_parameters_to_context.argtypes = [c_void_p, c_void_p]
    _libs = (fmt, util, codec)
    return _libs


def _loaded_modules() -> list[str]:
    from ctypes import wintypes
    psapi, k32 = ctypes.WinDLL('psapi'), ctypes.WinDLL('kernel32')
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    proc = k32.GetCurrentProcess()
    arr = (wintypes.HMODULE * 1024)()
    need = wintypes.DWORD()
    psapi.EnumProcessModules.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    psapi.GetModuleFileNameExW.argtypes = [wintypes.HANDLE, wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]
    if not psapi.EnumProcessModules(proc, arr, ctypes.sizeof(arr), ctypes.byref(need)):
        return []
    out = []
    buf = ctypes.create_unicode_buffer(1024)
    for i in range(min(1024, need.value // ctypes.sizeof(wintypes.HMODULE))):
        if arr[i] and psapi.GetModuleFileNameExW(proc, arr[i], buf, 1024):
            out.append(buf.value)
    return out


def _err(code: int) -> str:
    _, util, _ = _load()
    buf = ctypes.create_string_buffer(256)
    util.av_strerror(code, buf, 256)
    return buf.value.decode(errors='replace')


class CaptureError(Exception):
    pass


@dataclass
class StreamInfo:
    index: int
    kind: str            # 'video' | 'audio'
    codec: str           # 'h264', 'mjpeg', 'pcm_s16le', ...
    width: int = 0
    height: int = 0
    sample_rate: int = 0
    layout: str = ''
    pix_fmt: str = ''


@dataclass
class VideoMode:
    codec: str
    width: int
    height: int
    max_fps: float


def list_video_modes(device: str) -> list[VideoMode]:
    """Formats the camera offers, parsed from the dshow ``list_options`` log."""
    modes: list[VideoMode] = []
    av.logging.set_level(av.logging.INFO)
    try:
        with av.logging.Capture() as logs:
            try:
                av.open(f'video={device}', format='dshow', options={'list_options': 'true'})
            except Exception:
                pass
    finally:
        av.logging.set_level(None)
    codec = None
    for _, _, line in logs:
        m = re.search(r'vcodec=(\w+)', line)
        if m:
            codec = m.group(1)
        m = re.search(r'pixel_format=(\w+)', line)
        if m:
            codec = 'raw'
        m = re.search(r'max s=(\d+)x(\d+) fps=([\d.]+)', line)
        if m and codec:
            mode = VideoMode(codec, int(m.group(1)), int(m.group(2)), float(m.group(3)))
            if mode not in modes:
                modes.append(mode)
    return modes


def list_audio_formats(device: str) -> list[tuple[int, int]]:
    """(rate, channels) pairs the microphone offers."""
    out = []
    av.logging.set_level(av.logging.INFO)
    try:
        with av.logging.Capture() as logs:
            try:
                av.open(f'audio={device}', format='dshow', options={'list_options': 'true'})
            except Exception:
                pass
    finally:
        av.logging.set_level(None)
    for _, _, line in logs:
        m = re.search(r'ch=\s*(\d+), bits=16, rate=\s*(\d+)', line)
        if m and (int(m.group(2)), int(m.group(1))) not in out:
            out.append((int(m.group(2)), int(m.group(1))))
    return out


class DshowCapture:
    """One dshow input with a video stream and optionally an audio stream (same clock)."""

    def __init__(self, video: str, audio: str | None, width: int, height: int, fps: float,
                 codec: str = 'h264', audio_rate: int | None = None, audio_channels: int | None = None):
        self.video, self.audio = video, audio
        self.width, self.height, self.fps, self.codec = width, height, fps, codec
        self.audio_rate, self.audio_channels = audio_rate, audio_channels
        self._ctx = None
        self._pkt = None
        self.streams: list[StreamInfo] = []

    # -- opening -----------------------------------------------------------
    def open(self):
        fmt, util, codec = _load()
        ctx = fmt.avformat_alloc_context()
        if not ctx:
            raise CaptureError('out of memory')
        if self.codec in ('h264', 'mjpeg'):
            self._force_codec(ctx, AV_CODEC_ID_H264 if self.codec == 'h264' else AV_CODEC_ID_MJPEG)
        util.av_opt_set(ctx, b'fflags', b'+nonblock', 0)
        opts = c_void_p()
        o = {'video_size': f'{self.width}x{self.height}', 'framerate': f'{self.fps:g}',
             'rtbufsize': '256M'}
        if self.audio:
            o['audio_buffer_size'] = '20'
            if self.audio_rate:
                o['sample_rate'] = str(self.audio_rate)
            if self.audio_channels:
                o['channels'] = str(self.audio_channels)
        for k, v in o.items():
            util.av_dict_set(byref(opts), k.encode(), v.encode(), 0)
        url = f'video={self.video}' + (f':audio={self.audio}' if self.audio else '')
        p = c_void_p(ctx)
        r = fmt.avformat_open_input(byref(p), url.encode('utf-8'), fmt.av_find_input_format(b'dshow'), byref(opts))
        util.av_dict_free(byref(opts))
        if r < 0:
            raise CaptureError(_err(r))
        self._ctx = p.value
        self._pkt = codec.av_packet_alloc()
        self.streams = self._read_streams()

    def _force_codec(self, ctx, codec_id):
        _, util, _ = _load()

        def find64(val):
            b = ctypes.string_at(ctx, 1024)
            return [i for i in range(0, 1016, 4) if int.from_bytes(b[i:i + 8], 'little', signed=True) == val]

        old_p = c_int64()
        util.av_opt_get_int(ctx, b'probesize', 0, byref(old_p))
        util.av_opt_set_int(ctx, b'probesize', 0x1234567, 0)
        util.av_opt_set_int(ctx, b'analyzeduration', 0x7654321, 0)
        pp, ad = find64(0x1234567), find64(0x7654321)
        util.av_opt_set_int(ctx, b'probesize', old_p.value, 0)
        util.av_opt_set_int(ctx, b'analyzeduration', 0, 0)
        if len(pp) != 1 or ad != [pp[0] + 8]:
            return  # unknown layout: let dshow pick
        # probesize, max_analyze_duration, key, keylen, nb_programs, programs, video_codec_id
        off = pp[0] + 40
        ids = ctypes.string_at(ctx + off, 16)
        if ids != bytes(16):
            return
        ctypes.c_int.from_address(ctx + off).value = codec_id

    def _read_streams(self) -> list[StreamInfo]:
        _, util, codec = _load()
        ctx = self._ctx
        nb = ctypes.c_uint.from_address(ctx + 44).value
        arr = ctypes.c_void_p.from_address(ctx + 48).value
        out = []
        for i in range(nb):
            st = ctypes.c_void_p.from_address(arr + 8 * i).value
            cp = ctypes.c_void_p.from_address(st + 16).value
            ctype = ctypes.c_int.from_address(cp).value
            cc = codec.avcodec_alloc_context3(None)
            codec.avcodec_parameters_to_context(cc, cp)

            def gs(name):
                v = c_void_p()
                if util.av_opt_get(cc, name, 0, byref(v)) < 0 or not v.value:
                    return ''
                s = ctypes.string_at(v.value).decode(errors='replace')
                util.av_free(v)
                return s

            def gi(name):
                v = c_int64()
                return v.value if util.av_opt_get_int(cc, name, 0, byref(v)) >= 0 else 0

            cid = ctypes.c_int.from_address(cp + 4).value
            name = {AV_CODEC_ID_H264: 'h264', AV_CODEC_ID_MJPEG: 'mjpeg', 0x10000: 'pcm_s16le'}.get(cid, f'id{cid}')
            if ctype == AVMEDIA_TYPE_VIDEO:
                size = gs(b'video_size')
                w, h = (int(x) for x in size.split('x')) if 'x' in size else (self.width, self.height)
                info = StreamInfo(i, 'video', name, width=w, height=h, pix_fmt=gs(b'pixel_format'))
                if name.startswith('id'):
                    info.codec = 'raw'
            else:
                info = StreamInfo(i, 'audio', name, sample_rate=int(gi(b'ar')), layout=gs(b'ch_layout') or 'stereo')
            cc_p = c_void_p(cc)
            codec.avcodec_free_context(byref(cc_p))
            out.append(info)
        return out

    @property
    def video_stream(self) -> StreamInfo | None:
        return next((s for s in self.streams if s.kind == 'video'), None)

    @property
    def audio_stream(self) -> StreamInfo | None:
        return next((s for s in self.streams if s.kind == 'audio'), None)

    # -- reading -----------------------------------------------------------
    def read(self):
        """Returns (stream_index, data, pts_100ns) or None when nothing is ready.

        Raises CaptureError when the device is gone."""
        fmt, _, codec = _load()
        pkt = self._pkt
        r = fmt.av_read_frame(self._ctx, pkt)
        if r == AVERROR_EAGAIN:
            return None
        if r < 0:
            raise CaptureError(_err(r))
        try:
            pts = ctypes.c_int64.from_address(pkt + 8).value
            data = ctypes.c_void_p.from_address(pkt + 24).value
            size = ctypes.c_int.from_address(pkt + 32).value
            si = ctypes.c_int.from_address(pkt + 36).value
            return si, ctypes.string_at(data, size), pts
        finally:
            codec.av_packet_unref(pkt)

    def close(self):
        fmt, _, codec = _load()
        if self._pkt:
            p = c_void_p(self._pkt)
            codec.av_packet_free(byref(p))
            self._pkt = None
        if self._ctx:
            p = c_void_p(self._ctx)
            fmt.avformat_close_input(byref(p))
            self._ctx = None


_NAL_RE = re.compile(rb'\x00\x00\x01(.)', re.S)


def h264_nal_types(data: bytes, limit: int = 4096) -> list[int]:
    return [m.group(1)[0] & 0x1F for m in _NAL_RE.finditer(data[:limit])]


def h264_is_keyframe(data: bytes) -> bool:
    return 5 in h264_nal_types(data)


def h264_parameter_sets(data: bytes) -> bytes:
    """SPS/PPS (Annex B) that precede the first slice of a keyframe."""
    for m in _NAL_RE.finditer(data[:4096]):
        if m.group(1)[0] & 0x1F in (1, 5):
            start = m.start()
            if start > 0 and data[start - 1] == 0:
                start -= 1
            return data[:start]
    return b''
