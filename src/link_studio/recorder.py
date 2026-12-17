"""Recorder (MKV, MP4 or AVI by the file extension): H.264 from the camera is copied as is, audio is encoded.

Matroska is written cluster by cluster and MP4 as fragments, both flushed about every second, so a file cut
short by a crash or a power loss still plays up to the last second.  AVI keeps its index at the end, so a cut
AVI needs the repair.  The next start re-muxes such a file to restore its duration and seek index.
"""
from __future__ import annotations

import os
import threading
from fractions import Fraction

import av

from .ffcapture import h264_parameter_sets

TB_DSHOW = Fraction(1, 10_000_000)

AUDIO_CODECS = {
    'aac': ('aac', 'fltp', None),
    'opus': ('libopus', 's16', 48000),
    'flac': ('flac', 's16', None),
    'pcm': ('pcm_s16le', 's16', None),
}
CONTAINERS = {     # extension: (FFmpeg muxer, options)
    'mkv': ('matroska', {'cluster_time_limit': '1000', 'flush_packets': '1'}),
    'mp4': ('mp4', {'movflags': 'frag_keyframe+empty_moov+default_base_moof', 'frag_duration': '1000000',
                    'flush_packets': '1'}),
    'avi': ('avi', {'flush_packets': '1'}),
}
AVI_AUDIO = {'opus': 'aac', 'flac': 'pcm'}     # AVI can't hold Opus or FLAC


def container_of(path: str) -> str:
    ext = os.path.splitext(path)[1].lower().lstrip('.')
    return ext if ext in CONTAINERS else 'mkv'


class MkvRecorder:
    def __init__(self, path: str, codec: str, width: int, height: int, fps: float,
                 audio_rate: int = 0, audio_layout: str = '', audio_codec: str = 'aac'):
        self.path = path
        self.codec = codec
        self.container = container_of(path)
        fmt, opts = CONTAINERS[self.container]
        self.out = av.open(path, 'w', format=fmt, container_options=dict(opts))
        self.width, self.height, self.fps = width, height, fps
        self.vs = None
        self.t0 = None
        self.bytes = 0
        # dshow may report the layout as "2 channels": encoders want a named layout
        lay = (audio_layout or 'stereo').lower()
        if lay not in ('mono', 'stereo'):
            lay = 'mono' if lay.startswith('1') else 'stereo'
        self.audio_rate, self.audio_layout = audio_rate, lay
        self.audio_codec = audio_codec if audio_codec in AUDIO_CODECS else 'aac'
        if self.container == 'avi':
            self.audio_codec = AVI_AUDIO.get(self.audio_codec, self.audio_codec)
        self.last_vpts = None
        # pause: nothing is written; on resume the gap is cut out of the timeline (from the next keyframe on)
        self.paused = self.resume_pending = False
        self.offset = self.last_rel = 0
        self.vrate = round(fps) or 30
        self.adec = self.aenc = self.resampler = None
        self.apts = None
        self._lock = threading.Lock()
        self._create_video_stream_if_ready(None)

    # -- video ------------------------------------------------------------
    def _create_video_stream_if_ready(self, keyframe: bytes | None):
        if self.vs is not None:
            return True
        if self.codec == 'h264':
            if keyframe is None:
                return False
            vs = self.out.add_stream('h264', rate=round(self.fps) or 30)
            vs.codec_context.extradata = h264_parameter_sets(keyframe)
        else:
            vs = self.out.add_stream('mjpeg', rate=round(self.fps) or 30)
        vs.width, vs.height = self.width, self.height
        self.vs = vs
        if self.audio_rate:
            self._create_audio_stream()
        return True

    def _create_audio_stream(self):
        name, fmt, rate = AUDIO_CODECS[self.audio_codec]
        rate = rate or self.audio_rate
        self.aenc = self.out.add_stream(name, rate=rate, layout=self.audio_layout)
        if name == 'aac':
            self.aenc.bit_rate = 192_000
        elif name == 'libopus':
            self.aenc.bit_rate = 160_000
        self.adec = av.CodecContext.create('pcm_s16le', 'r')
        self.adec.sample_rate = self.audio_rate
        self.adec.layout = self.audio_layout
        self.resampler = av.AudioResampler(format=fmt, layout=self.audio_layout, rate=rate)

    def write_video(self, data: bytes, pts: int, key: bool):
        with self._lock:
            if self.out is None:
                return
            if self.vs is None:
                if not key or not self._create_video_stream_if_ready(data):
                    return
            if self.t0 is None:
                if not key:
                    return
                self.t0 = pts
            if self.paused:
                return
            if self.resume_pending:
                if not key:
                    return
                frame = 10_000_000 // self.vrate
                self.offset += max(0, (pts - self.t0 - self.offset) - self.last_rel - frame)
                self.resume_pending = False
            rel = self.last_rel = pts - self.t0 - self.offset
            p = av.Packet(data)
            if self.container == 'avi':
                # AVI counts frames: one tick per frame, never two frames on the same tick
                n = round(rel * self.vrate / 10_000_000)
                if self.last_vpts is not None and n <= self.last_vpts:
                    n = self.last_vpts + 1
                self.last_vpts = n
                p.pts = p.dts = n
                p.time_base = Fraction(1, self.vrate)
            else:
                p.pts = p.dts = rel
                p.time_base = TB_DSHOW
            p.is_keyframe = key
            p.stream = self.vs
            self.out.mux(p)
            self.bytes += len(data)

    # -- audio ------------------------------------------------------------
    def write_audio(self, data: bytes, pts: int, muted: bool):
        with self._lock:
            if self.out is None or self.aenc is None or self.t0 is None or pts < self.t0:
                return
            if self.paused or self.resume_pending:
                return
            p = av.Packet(bytes(len(data)) if muted else data)
            p.pts = pts - self.t0 - self.offset
            p.time_base = TB_DSHOW
            for frame in self.adec.decode(p):
                for f in self.resampler.resample(frame):
                    self._encode(f)

    def _encode(self, f):
        if self.apts is None:
            # first audio sample lands where it was captured, then samples just follow
            self.apts = int(float(f.pts * f.time_base) * self.aenc.rate) if f.pts is not None else 0
        elif f.pts is not None:
            # the microphone dropped out for a while: fill the hole with silence, so the sound stays in step
            hole = int(float(f.pts * f.time_base) * self.aenc.rate) - self.apts
            if hole > self.aenc.rate // 10:
                self._silence(hole, f)
        self._write_samples(f)

    def _silence(self, samples: int, like):
        while samples > 0:
            n = min(samples, self.aenc.rate)
            f = av.AudioFrame(like.format.name, like.layout.name, n)
            f.sample_rate = self.aenc.rate
            for plane in f.planes:
                plane.update(bytes(plane.buffer_size))
            self._write_samples(f)
            samples -= n

    def _write_samples(self, f):
        f.pts = self.apts
        f.time_base = Fraction(1, self.aenc.rate)
        self.apts += f.samples
        for q in self.aenc.encode(f):
            self.out.mux(q)
            self.bytes += q.size

    # -- pause ------------------------------------------------------------
    def set_paused(self, on: bool):
        with self._lock:
            if on:
                self.paused = True
            elif self.paused:
                self.paused, self.resume_pending = False, True

    def seconds(self, pts: int) -> float:
        """Recorded length so far (pauses not counted)."""
        if self.t0 is None:
            return 0.0
        if self.paused or self.resume_pending:
            return self.last_rel / 1e7
        return max(0, pts - self.t0 - self.offset) / 1e7

    # -- finish -----------------------------------------------------------
    def close(self):
        with self._lock:
            if self.out is None:
                return
            try:
                if self.aenc is not None and self.apts is not None:
                    for f in self.resampler.resample(None) if self.resampler else []:
                        self._encode(f)
                    for q in self.aenc.encode(None):
                        self.out.mux(q)
            finally:
                self.out.close()
                self.out = None


def _drop_partial_mp4_box(path: str):
    """A crash can leave half a fragment header (moof) at the end of an MP4, which FFmpeg refuses to open:
    cut the file at the start of that last, incomplete box (its frames were lost anyway)."""
    size = os.path.getsize(path)
    pos, head = 0, b''
    with open(path, 'rb') as f:
        while pos + 8 <= size:
            f.seek(pos)
            head = f.read(16)
            n = int.from_bytes(head[:4], 'big')
            if n == 1 and len(head) >= 16:
                n = int.from_bytes(head[8:16], 'big')
            elif n == 0:
                n = size - pos
            if n < 8 or pos + n > size:
                break
            pos += n
    if pos < size and head[4:8] != b'mdat':
        os.truncate(path, pos)


def repair(path: str) -> bool:
    """Re-mux a recording that was not closed properly (restores duration and index)."""
    kind = container_of(path)
    if kind == 'mp4':
        try:
            _drop_partial_mp4_box(path)
        except OSError:
            pass
    tmp = path + '.repair.' + kind
    try:
        # MP4 comes out as a plain (not fragmented) file with a full index
        with av.open(path) as src, av.open(tmp, 'w', format=CONTAINERS[kind][0]) as dst:
            mapping = {}
            for s in src.streams:
                if s.type in ('video', 'audio'):
                    mapping[s.index] = dst.add_stream_from_template(s)
            for pkt in src.demux():
                if pkt.dts is None or pkt.size == 0 or pkt.stream.index not in mapping:
                    continue
                pkt.stream = mapping[pkt.stream.index]
                dst.mux(pkt)
        os.replace(tmp, path)
        return True
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False
