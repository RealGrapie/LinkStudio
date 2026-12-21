"""Camera control thread: hot-plug detection, UVC controls, smooth pan/tilt."""
from __future__ import annotations

import math
import struct
import time

import comtypes
from PySide6.QtCore import QObject, QTimer, Signal, Slot

from . import uvc
from .uvc import PROPSET_CAMERA as CAMSET, PROPSET_PROCAMP as PROCSET

# keys the UI knows, mapped to (property set, id)
CONTROLS = {
    'pan': (CAMSET, uvc.CAM['pan']),
    'tilt': (CAMSET, uvc.CAM['tilt']),
    'zoom': (CAMSET, uvc.CAM['zoom']),
    'roll': (CAMSET, uvc.CAM['roll']),         # horizontal fine-tuning, -100..100
    'focus': (CAMSET, uvc.CAM['focus']),
    'brightness': (PROCSET, uvc.PROC['brightness']),
    'contrast': (PROCSET, uvc.PROC['contrast']),
    'saturation': (PROCSET, uvc.PROC['saturation']),
    'sharpness': (PROCSET, uvc.PROC['sharpness']),
    'hue': (PROCSET, uvc.PROC['hue']),
    'whitebalance': (PROCSET, uvc.PROC['whitebalance']),
    'powerline': (PROCSET, uvc.PROC['powerline']),
}
AUTO_CAPABLE = {'focus', 'whitebalance'}
IMAGE_KEYS = ['brightness', 'contrast', 'saturation', 'sharpness', 'hue', 'whitebalance', 'powerline', 'focus',
              'aeAuto', 'ev', 'iso', 'shutter']

# vendor extension unit (XU 9) selectors, checked on a Link with firmware 1.4.x
XU_MODE = 2            # 52 bytes: [mode, flag, 0...]
XU_EV = 9              # int16, 256 per EV (auto exposure only)
XU_GIMBAL_RESET = 14   # write 1
XU_TRACK_SPEED = 18    # 0 quick, 1 ordinary, 2 slow
XU_FRAMING = 19        # 1 head, 2 half body, 3 full body
XU_PT_SPEED = 22       # [pan dir, pan speed, tilt dir, tilt speed]; dir 1/0xff/0, speed 1..30 ~ 2.5 deg/s each
XU_ISO = 25            # uint16, manual exposure
XU_PT_ABS = 26         # int32 tilt, int32 pan, arc-seconds (both move together)
XU_SHUTTER = 29        # uint16, exposure 1/N s, manual exposure
XU_AE_MODE = 30        # 2 auto, 1 manual
XU_GESTURES = 5        # bit mask: 1 AI tracking, 2 zoom, 3 whiteboard (bit 0 is accepted but always reads 0)
XU_CURVE = 16          # tone curve in manual exposure: 3 chunks of 255 bytes, 256 x uint16 (0..1023)
XU_FUNC = 27           # uint16 feature mask, read-modify-write (as the official app does)
FUNC_BITS = {'aiZoom': 0, 'hdr': 2, 'flip': 3, 'verticalMode': 5, 'tapTracking': 7, 'autoTracking': 8,
             'smartAdjust': 9, 'lockVertical': 10}
GESTURE_BITS = {'gestureTracking': 1, 'gestureZoom': 2, 'gestureWhiteboard': 3}
MODES = {'normal': (0, 0), 'tracking': (1, 0), 'whiteboard': (4, 1), 'overhead': (5, 3), 'deskview': (6, 0x10)}
MODE_NAMES = {0: 'normal', 1: 'tracking', 2: 'tracking', 4: 'whiteboard', 5: 'overhead', 6: 'deskview'}
EV_STEP = 256 / 3      # UI works in thirds of a stop
SPEED_UNIT = 2.5       # deg/s per relative-speed step


def curve_points(points) -> list[list[float]]:
    """Curve control points as [[x, y], ...] in 0..1, in the order they were added ([0] left end, [1] right end).
    Old prefs stored evenly spaced y values; those are converted. Like the official editor, no point is lower than
    the one to its left (older prefs could have that; such a point is raised)."""
    pts = list(points or [])
    if len(pts) < 2:
        return [[0.0, 0.0], [1.0, 1.0]]
    if not isinstance(pts[0], (list, tuple)):
        ys = [float(v) for v in pts]
        n = len(ys) - 1
        pts = [[0.0, ys[0]], [1.0, ys[n]]] + [[i / n, ys[i]] for i in range(1, n)]
    out = [[max(0.0, min(1.0, float(x))), max(0.0, min(1.0, float(y)))] for x, y in pts]
    low = 0.0
    for p in sorted(out, key=lambda p: p[0]):
        p[1] = low = max(low, p[1])
    return out


def _cr_centripetal(p0, p1, p2, p3, u):
    """Centripetal Catmull-Rom (alpha 0.5) between p1 and p2, u in 0..1 (Barry-Goldman)."""
    t0 = 0.0
    t1 = math.dist(p0, p1) ** 0.5 + t0
    t2 = math.dist(p1, p2) ** 0.5 + t1
    t3 = math.dist(p2, p3) ** 0.5 + t2
    t = (t2 - t1) * u + t1

    def lerp(a, b, ta, tb):
        return ((tb - t) * a[0] + (t - ta) * b[0]) / (tb - ta), ((tb - t) * a[1] + (t - ta) * b[1]) / (tb - ta)
    a1, a2, a3 = lerp(p0, p1, t0, t1), lerp(p1, p2, t1, t2), lerp(p2, p3, t2, t3)
    return lerp(lerp(a1, a2, t0, t2), lerp(a2, a3, t1, t3), t1, t2)


# the official app keeps its two hidden end points where the default corners put them (y up here)
CURVE_PHANTOMS = ((-0.1, -0.1), (1.1, 1.1))


def curve_values(points) -> list[int]:
    """The 256 camera values for the curve, computed exactly like Insta360 Link Controller 2.2.5 does it
    (reverse engineered 2026-12-07, matches its writes to 1 of 1023): centripetal Catmull-Rom through the
    points plus the two fixed hidden ends, sampled per segment in 256 * dx even steps of the curve parameter,
    a dip becomes previous + 1, at most the next point's value (so it can still go down), padded to 256."""
    pts = sorted((float(x), float(y)) for x, y in curve_points(points))
    if pts == [(0.0, 0.0), (1.0, 1.0)]:
        return [min(4 * i, 1023) for i in range(256)]     # its reset sends this straight line, not the spline
    ext =[CURVE_PHANTOMS[0], *pts, CURVE_PHANTOMS[1]]
    vals: list[int] = []
    for k in range(len(pts) - 1):
        steps = (pts[k + 1][0] - pts[k][0]) * 256
        cap = 1023 - int((1 - pts[k + 1][1]) * 1023)     # a dip is held at the next point's level
        j = 0
        while j < steps and len(vals) < 256:
            x, y = _cr_centripetal(*ext[k:k + 4], j / steps)
            j += 1
            if math.isnan(x) or math.isnan(y) or (x == 0 and y == 1) or not 0 <= x <= 1:
                continue
            v = max(0.0, min(1.0, y)) * 1023
            if vals and vals[-1] > v:
                v = min(vals[-1] + 1, cap)
            vals.append(int(v))
    if not vals:
        vals = [0]
    while len(vals) < 256:
        vals.append(min(vals[-1] + 1, 1023))
    if pts[-1][1] == 1:
        vals[255] = 1023
    return vals


class ControlWorker(QObject):
    connected = Signal('QVariantMap')     # info + ranges
    disconnected = Signal()
    stateChanged = Signal('QVariantMap')  # key -> value, key+'Auto' -> bool
    xuDump = Signal('QVariantMap')
    notice = Signal(str)                  # one-off camera events for a dialog, e.g. 'whiteboardFailed'

    def __init__(self):
        super().__init__()
        self.cam: uvc.KsCamera | None = None
        self.device: uvc.Device | None = None
        self.ranges: dict[str, uvc.Range] = {}
        self.state: dict = {}
        self._pt_target = None          # (pan, tilt) floats, degrees
        self._pt_sent = None
        self._jog = (0.0, 0.0)          # degrees per second
        self._jog_t = 0.0
        self._poll = None
        self._move = None
        self._jog_timer = None
        self._jog_cmd = None
        self._xu = False                # vendor unit usable
        self._pt_cur = None             # last commanded (pan, tilt) while following a drag
        self._mode_retry = 0
        self._xlen: dict[int, int] = {}   # selector lengths
        self._pending: dict[str, int] = {}   # slider values waiting to be sent (only the latest goes out)
        self._wb_since = 0.0            # when whiteboard mode was asked for (the camera searches ~10 s)
        self._origin = None
        self._misses = 0                # polls in a row the camera did not answer
        self._zoom_t = 0.0              # when we last changed the zoom ourselves

    # ------------------------------------------------------------- lifecycle
    @Slot()
    def start(self):
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        self._poll = QTimer(self)
        self._poll.timeout.connect(self.poll)
        self._poll.start(1500)
        self._move = QTimer(self)       # follows the drag target with easing
        self._move.setInterval(16)
        self._move.timeout.connect(self._follow)
        self._jog_timer = QTimer(self)  # reads the position back while jogging
        self._jog_timer.setInterval(40)
        self._jog_timer.timeout.connect(self._jog_step)
        self._mode_timer = QTimer(self)
        self._mode_timer.setSingleShot(True)
        self._mode_timer.timeout.connect(self._check_mode)
        self.poll()

    @Slot()
    def shutdown(self):
        for t in (self._poll, self._move, self._jog_timer, self._mode_timer):
            if t:
                t.stop()
        if self.cam:
            self.cam.close()
            self.cam = None

    @Slot()
    def poll(self):
        if self.cam is None:
            try:
                dev = uvc.find_link()
            except Exception:
                dev = None
            if dev:
                self._open(dev)
        else:
            try:
                zoom = self.cam.get(CAMSET, uvc.CAM['zoom'])[0]
            except Exception:
                # one hiccup is not an unplugged camera (and would cut a recording): ask twice more
                self._misses += 1
                if self._misses < 3:
                    QTimer.singleShot(400, self.poll)
                else:
                    self._lost()
                return
            self._misses = 0
            delta = {}
            if time.monotonic() - self._zoom_t > 2:     # a gesture or another program may have zoomed
                delta['zoom'] = zoom
            if self._xu:
                self._read_xu(delta, light=True)
                if not self._move.isActive() and not self._jog_timer.isActive():
                    try:
                        delta['pan'], delta['tilt'] = self._read_pos()
                        self._pt_sent = (delta['pan'], delta['tilt'])
                        if self._origin is None:    # the camera may have turned by itself: forget our old place
                            self._pt_cur = None
                    except Exception:
                        pass
            delta = {k: v for k, v in delta.items() if self.state.get(k) != v}
            if delta:
                self.state.update(delta)
                self.stateChanged.emit(delta)

    def _open(self, dev: uvc.Device):
        try:
            cam = uvc.KsCamera(dev)
        except Exception:
            return
        self.cam, self.device = cam, dev
        self._xlen = {}
        self.ranges = {}
        for key, (pset, pid) in CONTROLS.items():
            r = cam.range(pset, pid)
            if r:
                self.ranges[key] = r
        serial = ''
        try:
            serial = cam.xu_get('main', 12).split(b'\0')[0].decode('ascii', 'replace')
        except Exception:
            pass
        firmware = ''
        try:
            import re
            runs = re.findall(rb'[\x20-\x7e]{4,}', cam.xu_get('main', 3))
            firmware = next((r.decode() for r in runs if re.match(rb'v?\d+(\.\d+){2,}', r)), '')   # e.g. v1.4.8.8_build2
        except Exception:
            pass
        try:
            cam.xu_get('main', XU_PT_ABS, 8)
            self._xu = True
        except Exception:
            self._xu = False
        self._read_all()
        info = {
            'name': f'Link-{serial[-6:]}' if serial else dev.name,
            'model': dev.name,
            'serial': serial,
            'firmware': firmware,
            'xu': self._xu,
            'path': dev.path,
            'ranges': {k: {'min': r.min, 'max': r.max, 'step': r.step, 'default': r.default}
                       for k, r in self.ranges.items()},
        }
        self.connected.emit(info)
        self.stateChanged.emit(dict(self.state))

    def _lost(self):
        if self.cam:
            self.cam.close()
        self.cam = None
        self._xu = False
        self._jog = (0.0, 0.0)
        self._jog_cmd = None
        self._misses = 0
        self._pt_target = self._pt_cur = self._origin = None
        self._jog_timer.stop()
        self._move.stop()
        self.disconnected.emit()

    def _read_all(self):
        for key, (pset, pid) in CONTROLS.items():
            if key not in self.ranges:
                continue
            try:
                v, auto = self.cam.get(pset, pid)
            except Exception:
                continue
            self.state[key] = v
            if key in AUTO_CAPABLE:
                self.state[key + 'Auto'] = auto
        if self._xu:
            self._read_xu(self.state)
        self._pt_sent = (self.state.get('pan', 0), self.state.get('tilt', 0))

    def _xget(self, sel, fmt):
        n = self._xlen.get(sel)
        if n is None:
            n = self._xlen[sel] = len(self.cam.xu_get('main', sel))
        return struct.unpack_from(fmt, self.cam.xu_get('main', sel, n))

    def _xset(self, sel, fmt, *values):
        try:
            self.cam.xu_set('main', sel, struct.pack(fmt, *values))
            return True
        except Exception:
            return False

    def _read_pos(self):
        """Live position in degrees, 0.1 degree precision."""
        tilt, pan = self._xget(XU_PT_ABS, '<ii')
        return round(pan / 3600, 1), round(tilt / 3600, 1)

    def _read_xu(self, out: dict, light=False):
        """Vendor state. light: only what can change on its own (mode, live exposure)."""
        try:
            m, flag = self._xget(XU_MODE, '<BB')
            if m in MODE_NAMES:
                out['mode'] = MODE_NAMES[m]
            # whiteboard: [4, 1] while the camera looks for the board; with no board it gives up after
            # ~10 s and drops to [0, 3] on its own
            out['wbSearching'] = m == 4 and flag == 1 and time.monotonic() - self._wb_since < 12
            out['wbFound'] = m == 4 and flag == 2  # board found; the camera crops to it
            if m == 0 and flag == 3 and self.state.get('mode') == 'whiteboard':
                self.notice.emit('whiteboardFailed')
            ae = self._xget(XU_AE_MODE, '<B')[0]
            out['aeAuto'] = ae != 1
            if out['aeAuto'] or not light:
                out['iso'] = self._xget(XU_ISO, '<H')[0]
                out['shutter'] = self._xget(XU_SHUTTER, '<H')[0]
            if light:
                return
            out['ev'] = round(self._xget(XU_EV, '<h')[0] / EV_STEP)
            mask = self._xget(XU_FUNC, '<H')[0]
            for k, bit in FUNC_BITS.items():
                out[k] = bool(mask >> bit & 1)
            g = self._xget(XU_GESTURES, '<B')[0]
            for k, bit in GESTURE_BITS.items():
                out[k] = bool(g >> bit & 1)
            out['framing'] = self._xget(XU_FRAMING, '<B')[0]
            out['trackSpeed'] = self._xget(XU_TRACK_SPEED, '<B')[0]
            out['pan'], out['tilt'] = self._read_pos()
        except Exception:
            pass

    def _safe(self, fn, *a):
        if not self.cam:
            return False
        try:
            fn(*a)
            return True
        except Exception:
            return False

    # ------------------------------------------------------------- generic
    @Slot()
    def refresh(self):
        if self.cam:
            self._read_all()
            self.stateChanged.emit(dict(self.state))

    @Slot(str, int)
    def setValue(self, key: str, value: int):
        if key in ('aeAuto', 'framing', 'trackSpeed'):
            if key == 'aeAuto':
                self._send_pending()    # a waiting ISO / shutter value would switch back to manual
            return self._set_xu(key, int(value))
        if key not in ('ev', 'iso', 'shutter') and (key not in CONTROLS or key not in self.ranges):
            return
        # a dragged slider queues many values and the camera answers slowly: send only the latest one,
        # after the calls already waiting in the queue, so the slider does not replay old values
        if not self._pending:
            QTimer.singleShot(0, self._send_pending)
        self._pending[key] = value

    def _send_pending(self):
        pending, self._pending = self._pending, {}
        for key, value in pending.items():
            if key in ('ev', 'iso', 'shutter'):
                self._set_xu(key, int(value))
            else:
                self._apply_value(key, value)

    def _apply_value(self, key: str, value: int):
        if not self.cam or key not in self.ranges:
            return
        r = self.ranges[key]
        value = max(r.min, min(r.max, int(round(value))))
        pset, pid = CONTROLS[key]
        if key == 'zoom':
            self._zoom_t = time.monotonic()
        if self._safe(self.cam.set, pset, pid, value, False):
            self.state[key] = value
            if key in AUTO_CAPABLE:
                self.state[key + 'Auto'] = False
            self.stateChanged.emit({key: value, **({key + 'Auto': False} if key in AUTO_CAPABLE else {})})

    @Slot(str, bool)
    def setAuto(self, key: str, on: bool):
        if not self.cam or key not in AUTO_CAPABLE or key not in self.ranges:
            return
        if on:
            self._pending.pop(key, None)    # a slider value still waiting would switch auto off again
        pset, pid = CONTROLS[key]
        if self._safe(self.cam.set, pset, pid, self.state.get(key, self.ranges[key].default), on):
            self.state[key + 'Auto'] = on
            self.stateChanged.emit({key + 'Auto': on})
            if on:
                QTimer.singleShot(800, self.refresh)

    def _set_xu(self, key, value):
        if not self.cam or not self._xu:
            return
        delta = {}
        if key == 'aeAuto':
            if not value:
                # keep the picture as it is: start manual mode from the values auto exposure picked
                try:
                    iso, shutter = self._xget(XU_ISO, '<H')[0], self._xget(XU_SHUTTER, '<H')[0]
                except Exception:
                    iso, shutter = self.state.get('iso', 400), self.state.get('shutter', 30)
            if not value:
                self._xset(XU_ISO, '<H', iso)
                self._xset(XU_SHUTTER, '<H', shutter)
                delta.update(iso=iso, shutter=shutter)
            if not self._xset(XU_AE_MODE, '<B', 2 if value else 1):
                return
            delta['aeAuto'] = bool(value)
        elif key == 'ev':
            value = max(-9, min(9, value))
            if self._xset(XU_EV, '<h', int(round(value * EV_STEP))):
                delta['ev'] = value
        elif key == 'iso':
            value = max(100, min(6400, value))
            if self.state.get('aeAuto', True):
                self._set_xu('aeAuto', 0)
            if self._xset(XU_ISO, '<H', value):
                delta['iso'] = value
        elif key == 'shutter':
            value = max(1, min(10000, value))
            if self.state.get('aeAuto', True):
                self._set_xu('aeAuto', 0)
            if self._xset(XU_SHUTTER, '<H', value):
                delta['shutter'] = value
        elif key == 'framing':
            if self._xset(XU_FRAMING, '<B', max(1, min(3, value))):
                delta['framing'] = value
        elif key == 'trackSpeed':
            if self._xset(XU_TRACK_SPEED, '<B', max(0, min(2, value))):
                delta['trackSpeed'] = value
        if delta:
            self.state.update(delta)
            self.stateChanged.emit(delta)

    @Slot(str, bool)
    def setFlag(self, key: str, on: bool):
        """Feature switches and gestures (bit masks, changed one bit at a time)."""
        if not self.cam or not self._xu:
            return
        try:
            if key in FUNC_BITS:
                sel, fmt, bit = XU_FUNC, '<H', FUNC_BITS[key]
            elif key in GESTURE_BITS:
                sel, fmt, bit = XU_GESTURES, '<B', GESTURE_BITS[key]
            else:
                return
            mask = self._xget(sel, fmt)[0]
            mask = mask | (1 << bit) if on else mask & ~(1 << bit)
        except Exception:
            return
        if key == 'verticalMode':
            # the camera restarts with the new set of resolutions; hot-plug picks it up again
            self._xset(sel, fmt, mask)
            return
        if self._xset(sel, fmt, mask):
            self.state[key] = bool(on)
            self.stateChanged.emit({key: bool(on)})

    @Slot('QVariantList')
    def setCurve(self, points):
        """Tone curve from [x, y] control points (0..1), used in manual exposure."""
        if not self.cam or not self._xu:
            return
        vals = curve_values(points)
        for start, kind, last in ((0, 2, 0), (126, 2, 0), (252, 1, 1)):
            chunk = bytes([start, kind, last]) + struct.pack(f'<{len(vals[start:start + 126])}H', *vals[start:start + 126])
            try:
                self.cam.xu_set('main', XU_CURVE, chunk.ljust(255, b'\0'))
            except Exception:
                return

    @Slot(str)
    def setMode(self, name: str):
        if not self.cam or not self._xu or name not in MODES:
            return
        m, f = MODES[name]
        if self._xset(XU_MODE, '<BB50x', m, f):
            self.state['mode'] = name
            self.stateChanged.emit({'mode': name})
            self._mode_retry = 3 if name == 'tracking' else 0
            self._mode_timer.start(1200)
            if name == 'whiteboard':
                self._wb_since = time.monotonic()
                self.state['wbSearching'] = True
                self.state['wbFound'] = False
                self.stateChanged.emit({'wbSearching': True, 'wbFound': False})

    def _check_mode(self):
        """Tracking sometimes falls back right after the switch: send it again a few times."""
        if not self.cam:
            return
        try:
            m = self._xget(XU_MODE, '<B')[0]
        except Exception:
            return
        if m == 0xff:
            self._mode_timer.start(400)
            return
        want = self.state.get('mode')
        if want == 'tracking' and m == 0 and self._mode_retry > 0:
            self._mode_retry -= 1
            self._xset(XU_MODE, '<BB50x', 1, 0)
            self._mode_timer.start(1200)
            return
        if m in MODE_NAMES and MODE_NAMES[m] != want:
            self.state['mode'] = MODE_NAMES[m]
            self.stateChanged.emit({'mode': MODE_NAMES[m]})
        if self._xu:
            QTimer.singleShot(600, self._emit_pos)

    @Slot('QVariantMap')
    def applyImage(self, values: dict):
        """Restore a saved set of picture settings."""
        for key in IMAGE_KEYS:
            if key in ('iso', 'shutter') and values.get('aeAuto', True):
                continue
            if key + 'Auto' in values and values[key + 'Auto']:
                self.setAuto(key, True)
            elif key in values:
                self.setValue(key, int(values[key]))

    @Slot()
    def resetImage(self):
        self._send_pending()
        for key in IMAGE_KEYS:
            if key in self.ranges:
                if key in AUTO_CAPABLE:
                    self.setAuto(key, True)
                elif key == 'powerline':
                    self.setValue(key, 3 if self.ranges[key].max >= 3 else 0)
                else:
                    self.setValue(key, self.ranges[key].default if key == 'hue' else
                                  (self.ranges[key].min + self.ranges[key].max) // 2)
        if self._xu:
            self._set_xu('aeAuto', 1)
            self._set_xu('ev', 0)

    @Slot()
    def factoryReset(self):
        """What the official app sends for "Restore factory settings" (no single camera command exists):
        picture defaults, linear tone curve, gestures on, normal tracking speed, features off. The camera
        restarts at the end because the portrait / 60 fps mode is switched off too."""
        if not self.cam:
            return
        self.resetImage()
        self.setValue('roll', 0)
        if not self._xu:
            return
        self.setCurve([0, 1])
        self._set_xu('trackSpeed', 1)
        self._send_pending()        # the picture sliders must arrive before the camera restarts
        try:
            self._xset(XU_GESTURES, '<B', self._xget(XU_GESTURES, '<B')[0] | 0x0f)
            mask = self._xget(XU_FUNC, '<H')[0]
            for k in ('aiZoom', 'hdr', 'flip', 'smartAdjust', 'lockVertical'):
                mask &= ~(1 << FUNC_BITS[k])
            self._xset(XU_FUNC, '<H', mask)
            self._read_xu(self.state)
            self.stateChanged.emit(dict(self.state))
            if mask >> FUNC_BITS['verticalMode'] & 1:
                self._xset(XU_FUNC, '<H', mask & ~(1 << FUNC_BITS['verticalMode']))   # restarts the camera
        except Exception:
            pass

    # ------------------------------------------------------------- pan / tilt / zoom
    def _clamp_pt(self, pan, tilt):
        rp, rt = self.ranges.get('pan'), self.ranges.get('tilt')
        if rp:
            pan = max(rp.min, min(rp.max, pan))
        if rt:
            tilt = max(rt.min, min(rt.max, tilt))
        return pan, tilt

    @Slot(float, float)
    def moveTo(self, pan: float, tilt: float):
        """Drag target; the camera follows it with a short ease so diagonal moves stay smooth."""
        self._pt_target = self._clamp_pt(pan, tilt)
        if not self._move.isActive():
            if self._pt_cur is None:
                self._pt_cur = (float(self.state.get('pan', 0)), float(self.state.get('tilt', 0)))
            self._move.start()

    def _follow(self):
        if self._pt_target is None or not self.cam:
            self._move.stop()
            return
        (tp, tt), (cp, ct) = self._pt_target, self._pt_cur
        dp, dt = tp - cp, tt - ct
        if abs(dp) < 0.05 and abs(dt) < 0.05:
            cp, ct = tp, tt
            self._move.stop()
        else:
            cp, ct = cp + dp * 0.4, ct + dt * 0.4
        self._pt_cur = (cp, ct)
        self._send_pt(cp, ct)

    def _send_pt(self, pan: float, tilt: float):
        if self._xu:
            pan, tilt = round(pan, 1), round(tilt, 1)
            if (pan, tilt) == self._pt_sent:
                return
            if not self._xset(XU_PT_ABS, '<ii', int(round(tilt * 3600)), int(round(pan * 3600))):
                return
        else:
            pan, tilt = int(round(pan)), int(round(tilt))
            if (pan, tilt) == self._pt_sent:
                return
            sent = self._pt_sent or (None, None)
            if pan != sent[0]:
                self._safe(self.cam.set, CAMSET, uvc.CAM['pan'], pan, False)
            if tilt != sent[1]:
                self._safe(self.cam.set, CAMSET, uvc.CAM['tilt'], tilt, False)
        self._pt_sent = (pan, tilt)
        self.state['pan'], self.state['tilt'] = pan, tilt
        self.stateChanged.emit({'pan': pan, 'tilt': tilt})

    def _flush_move(self):
        """Go straight to the target (presets, reset): the gimbal does its own smooth move."""
        self._move.stop()
        if self._pt_target is None or not self.cam:
            return
        self._pt_cur = None
        self._send_pt(*self._pt_target)

    @Slot(float, float)
    def jog(self, pan_speed: float, tilt_speed: float):
        """Continuous movement in degrees per second; (0, 0) stops."""
        if not self.cam:
            return
        self._jog = (pan_speed, tilt_speed)
        moving = bool(pan_speed or tilt_speed)
        if self._xu:
            self._move.stop()
            self._pt_target = self._pt_cur = None

            def axis(v, up):
                if not v:
                    return 0, 1
                spd = max(1, min(30, int(round(abs(v) / SPEED_UNIT))))
                return (up if v > 0 else (0xff if up == 1 else 1)), spd
            pd, ps = axis(pan_speed, 1)
            td, ts = axis(tilt_speed, 0xff)       # tilt: 0xff moves up
            cmd = (pd, ps, td, ts)
            if cmd != self._jog_cmd:
                ok = self._xset(XU_PT_SPEED, '<BBBB', *cmd)
                self._jog_cmd = cmd if ok else None
                if not ok and not moving:
                    QTimer.singleShot(100, self._stop_again)    # a lost "stop" would leave the camera turning
            if moving:
                if not self._jog_timer.isActive():
                    self._jog_timer.start(150)
            else:
                self._jog_timer.stop()
                QTimer.singleShot(250, self._emit_pos)
            return
        if moving:
            if self._pt_target is None:
                self._pt_target = (float(self.state.get('pan', 0)), float(self.state.get('tilt', 0)))
            self._jog_t = time.monotonic()
            if not self._jog_timer.isActive():
                self._jog_timer.start(40)
        else:
            self._jog_timer.stop()

    def _stop_again(self):
        if self.cam and self._jog == (0.0, 0.0) and self._jog_cmd is None:
            self.jog(0.0, 0.0)

    def _jog_step(self):
        if self._xu:
            self._emit_pos()
            return
        now = time.monotonic()
        dt, self._jog_t = now - self._jog_t, now
        pan, tilt = self._pt_target or (self.state.get('pan', 0), self.state.get('tilt', 0))
        self._pt_target = self._clamp_pt(pan + self._jog[0] * dt, tilt + self._jog[1] * dt)
        self._send_pt(*self._pt_target)

    def _emit_pos(self):
        if not self.cam or not self._xu:
            return
        try:
            pan, tilt = self._read_pos()
        except Exception:
            return
        self._pt_sent = (pan, tilt)
        if (self.state.get('pan'), self.state.get('tilt')) != (pan, tilt):
            self.state['pan'], self.state['tilt'] = pan, tilt
            self.stateChanged.emit({'pan': pan, 'tilt': tilt})

    @Slot(float, float)
    def moveBy(self, dpan: float, dtilt: float):
        """Drag / aim: offset from where the camera was when the gesture started."""
        if self._origin is None:
            self.syncTarget()
        self.moveTo(self._origin[0] + dpan, self._origin[1] + dtilt)

    @Slot()
    def endGesture(self):
        self._origin = None

    @Slot()
    def syncTarget(self):
        """Start of a drag: continue from the real position."""
        self._move.stop()
        if self._xu and self.cam:
            try:
                self.state['pan'], self.state['tilt'] = self._read_pos()
            except Exception:
                pass
        self._pt_cur = (float(self.state.get('pan', 0)), float(self.state.get('tilt', 0)))
        self._pt_target = self._pt_cur
        self._origin = self._pt_cur

    @Slot(int)
    def setZoom(self, value: int):
        self.setValue('zoom', value)

    @Slot()
    def resetView(self):
        self._jog_timer.stop()
        if self._jog_cmd and self._jog_cmd[0::2] != (0, 0):
            self.jog(0.0, 0.0)
        self._pt_target = (0.0, 0.0)
        self._flush_move()
        self.setValue('zoom', self.ranges['zoom'].min if 'zoom' in self.ranges else 100)

    @Slot(float, float, int)
    def goTo(self, pan: float, tilt: float, zoom: int):
        self._pt_target = self._clamp_pt(pan, tilt)
        self._flush_move()
        self.setValue('zoom', zoom)

    # ------------------------------------------------------------- extension units
    @Slot()
    def dumpXu(self):
        if not self.cam:
            return
        try:
            d = self.cam.xu_dump()
        except Exception:
            return
        self.xuDump.emit({u: {str(s): v.hex() for s, v in sels.items()} for u, sels in d.items()})
