"""The object QML talks to: camera state, preview, recording, presets, settings."""
from __future__ import annotations

import ctypes
import json
import os
import secrets
import subprocess
import sys
import threading
import time

from PySide6.QtCore import (Property, QLocale, QObject, QSettings, QStandardPaths, Qt, QThread, QTimer, QUrl, Signal,
                            Slot)
from PySide6.QtGui import QDesktopServices
from PySide6.QtMultimedia import QVideoSink

from . import ffcapture, recorder, updater, uvc
from .capture import CaptureConfig, CaptureWorker
from .control import IMAGE_KEYS, ControlWorker, curve_points
from .hotkeys import key_name
from .remote import Remote


def _image_key(k: str) -> bool:
    return k in IMAGE_KEYS or (k.endswith('Auto') and k[:-4] in IMAGE_KEYS)

VERSION = '1.1'

# the official app's defaults; they work while Link Studio is in front unless marked global (HOTKEYS_GLOBAL)
DEFAULT_HOTKEYS = {
    'modeTracking': 'Alt+T', 'modeWhiteboard': 'Alt+W', 'modeOverhead': 'Alt+O', 'modeDeskView': 'Alt+D',
    'gimbalUp': 'Alt+Up', 'gimbalDown': 'Alt+Down', 'gimbalLeft': 'Alt+Left', 'gimbalRight': 'Alt+Right',
    'gimbalReset': 'Alt+R', 'zoomIn': 'Alt++', 'zoomOut': 'Alt+-',
    **{f'preset{i}': f'Alt+{i % 10}' for i in range(1, 11)},
    'miniBar': 'Alt+M',
    'screenshot': 'Ctrl+Alt+P', 'record': 'Ctrl+Alt+R', 'pauseRecord': 'Ctrl+Alt+Q', 'preview': '',
    'showWindow': '', 'pip': '',
}
HOTKEYS_GLOBAL = {'screenshot': True, 'record': True, 'pauseRecord': True, 'preview': True, 'showWindow': True,
                  'pip': True}
HOTKEY_MODES = {'modeTracking': 'tracking', 'modeWhiteboard': 'whiteboard', 'modeOverhead': 'overhead',
                'modeDeskView': 'deskview'}
VFOV = 40.5          # vertical field of view at 1x, degrees (Insta360 Link, 16:9)
JOG_SPEED = 45.0     # degrees per second at full stick, 1x


def _ratio_of(w, h):
    r = w / h
    for name, val in (('16:9', 16 / 9), ('9:16', 9 / 16), ('4:3', 4 / 3), ('3:4', 3 / 4)):
        if abs(r - val) < 0.04:
            return name
    return f'{w}:{h}'


def _res_label(w, h):
    s = min(w, h)
    if s >= 2000:
        return '4K'
    return {1088: '1080p', 736: '720p'}.get(s, f'{s}p')


def _stamp():
    return time.strftime('%Y-%m-%d %H-%M-%S')


class Studio(QObject):
    # notify signals
    connectedChanged = Signal()
    infoChanged = Signal()
    camChanged = Signal()
    previewChanged = Signal()
    streamChanged = Signal()
    micChanged = Signal()
    audioLevelChanged = Signal()
    recordingChanged = Signal()
    recordStatsChanged = Signal()
    formatsChanged = Signal()
    presetsChanged = Signal()
    prefsChanged = Signal()
    hotkeysChanged = Signal()
    remoteChanged = Signal()
    toast = Signal(str, str, str)          # text, kind ('info'|'error'), path to reveal
    showWindowRequested = Signal()
    pipRequested = Signal()
    miniRequested = Signal()
    notice = Signal(str)                   # camera event that needs a dialog ('whiteboardFailed')
    xuDumped = Signal('QVariantMap')

    # internal, to the control thread
    _cSetValue = Signal(str, int)
    _cSetAuto = Signal(str, bool)
    _cMoveTo = Signal(float, float)
    _cJog = Signal(float, float)
    _cSync = Signal()
    _cReset = Signal()
    _cGoTo = Signal(float, float, int)
    _cApplyImage = Signal('QVariantMap')
    _cResetImage = Signal()
    _cRefresh = Signal()
    _cDumpXu = Signal()
    _cMoveBy = Signal(float, float)
    _cEndGesture = Signal()
    _cSetMode = Signal(str)
    _cSetFlag = Signal(str, bool)
    _cSetCurve = Signal('QVariantList')
    _cFactoryReset = Signal()
    _cShutdown = Signal()

    def __init__(self, app, hotkeys):
        super().__init__()
        self.app = app
        portable = updater.settings_file()
        self.settings = QSettings(portable, QSettings.Format.IniFormat) if portable else \
            QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope, 'Grapie', 'Link Studio')
        self._prefs = self._load_prefs()
        self._presets = self._load_json('presets', [])
        self._connected = False
        self._info: dict = {}
        self._cam: dict = {}
        self._preview_on = True
        self._stream_state = 'idle'      # idle | opening | live | error
        self._stream_error = ''
        self._stream_info: dict = {}
        self._mic_on = bool(self._prefs.get('micOn', True))
        self._audio_level = 0.0
        self._audio_devices: list[str] = []
        self._recording = False
        self._rec_seconds = 0.0
        self._rec_mb = 0.0
        self._rec_path = ''
        self._modes: list[ffcapture.VideoMode] = []
        self._formats: list = []
        self._format = dict(self._prefs.get('format') or {'w': 1920, 'h': 1080, 'fps': 30})
        self._drag_start = (0.0, 0.0)
        self._visible = True
        self._hotkey_failed: list[str] = []
        self._hk_target = (0.0, 0.0)
        self._update: dict | None = None      # newer release found at start
        self._update_state = ''                # '' | 'downloading' | 'installing'
        self._update_progress = 0.0
        self._update_status = ''
        self._hk_time = 0.0
        self._used_paths: set[str] = set()
        self._video_id = 0

        # control thread
        self._cthread = QThread()
        self._cthread.setObjectName('control')
        self.ctrl = ControlWorker()
        self.ctrl.moveToThread(self._cthread)
        self._cthread.started.connect(self.ctrl.start)
        self.ctrl.connected.connect(self._on_connected)
        self.ctrl.disconnected.connect(self._on_disconnected)
        self.ctrl.stateChanged.connect(self._on_state)
        self.ctrl.notice.connect(self.notice)
        self.ctrl.xuDump.connect(self.xuDumped)
        self._cSetValue.connect(self.ctrl.setValue)
        self._cSetAuto.connect(self.ctrl.setAuto)
        self._cMoveTo.connect(self.ctrl.moveTo)
        self._cJog.connect(self.ctrl.jog)
        self._cSync.connect(self.ctrl.syncTarget)
        self._cReset.connect(self.ctrl.resetView)
        self._cGoTo.connect(self.ctrl.goTo)
        self._cApplyImage.connect(self.ctrl.applyImage)
        self._cResetImage.connect(self.ctrl.resetImage)
        self._cRefresh.connect(self.ctrl.refresh)
        self._cDumpXu.connect(self.ctrl.dumpXu)
        self._cMoveBy.connect(self.ctrl.moveBy)
        self._cEndGesture.connect(self.ctrl.endGesture)
        self._cSetMode.connect(self.ctrl.setMode)
        self._cSetFlag.connect(self.ctrl.setFlag)
        self._cSetCurve.connect(self.ctrl.setCurve)
        self._cFactoryReset.connect(self.ctrl.factoryReset)
        self._cShutdown.connect(self.ctrl.shutdown)

        # capture
        self.cap = CaptureWorker()
        self.cap.muted = not self._mic_on
        self.cap.opened.connect(self._on_opened)
        self.cap.closed.connect(self._on_closed)
        self.cap.recordingStarted.connect(self._on_rec_started)
        self.cap.recordingStopped.connect(self._on_rec_stopped)
        self.cap.recordStats.connect(self._on_rec_stats)
        self.cap.recordingPart.connect(self._on_rec_part)
        self.cap.audioLevel.connect(self._on_level)
        self.cap.snapshot.connect(self._save_screenshot)

        self.hotkeys = hotkeys
        hotkeys.triggered.connect(self._on_hotkey)
        self._hotkeys_suspended = False
        app.applicationStateChanged.connect(self._on_app_state)
        self._apply_hotkeys()

        # phone remote
        self.remote = Remote()
        self.remote.command.connect(self._on_remote)
        self._jog_watch = QTimer(self)      # a phone that stops sending (screen off, Wi-Fi gone) stops the camera
        self._jog_watch.setSingleShot(True)
        self._jog_watch.setInterval(500)
        self._jog_watch.timeout.connect(self.stopJog)
        for sig in (self.camChanged, self.recordingChanged, self.presetsChanged, self.connectedChanged,
                    self.prefsChanged, self.recordStatsChanged, self.previewChanged, self.streamChanged):
            sig.connect(self._push_remote)
        if self._prefs.get('remoteOn'):
            self._start_remote()

        # "apply on start": while the saved picture is being put back, the camera's own values must not replace it
        self._startup_left = 0          # tries left; 0 = not restoring
        self._startup_timer = QTimer(self)
        self._startup_timer.setSingleShot(True)
        self._startup_timer.setInterval(2000)
        self._startup_timer.timeout.connect(self._check_startup)

        self._cthread.start()
        self._refresh_audio_devices()
        QTimer.singleShot(0, self._repair_unfinished)
        if self._prefs.get('updateCheck', True) and updater.kind():
            QTimer.singleShot(4000, self._check_update)

    # ================================================================ prefs
    def _load_json(self, key, default):
        raw = self.settings.value(key)
        if not raw:
            return default
        try:
            return json.loads(raw)
        except (TypeError, ValueError):
            return default

    def _load_prefs(self):
        videos = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MoviesLocation)
        pictures = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
        lang = 'ru' if QLocale.system().language() in (QLocale.Language.Russian, QLocale.Language.Ukrainian,
                                                         QLocale.Language.Belarusian) else 'en'
        prefs = {
            'lang': lang, 'theme': 'dark', 'closeAction': 'exit',
            'recordDir': videos, 'screenshotDir': pictures, 'audioCodec': 'aac', 'recordFormat': 'mkv',
            'audioDevice': '', 'micOn': True, 'format': None, 'hwDecode': True,
            'startupImage': False, 'startupValues': {}, 'hotkeys': dict(DEFAULT_HOTKEYS),
            'invertDrag': False, 'rightPanel': True, 'viewOpen': True, 'imageOpen': False,
            'activeRecording': '', 'pipPinned': True, 'recordSplitMin': 0, 'recordLimitMin': 0,
            'updateCheck': True,
        }
        prefs.update(self._load_json('prefs', {}))
        hk = dict(DEFAULT_HOTKEYS)
        hk.update(prefs.get('hotkeys') or {})
        prefs['hotkeys'] = hk
        hg = dict(HOTKEYS_GLOBAL)
        hg.update(prefs.get('hotkeysGlobal') or {})
        prefs['hotkeysGlobal'] = {a: bool(hg.get(a)) for a in DEFAULT_HOTKEYS}
        return prefs

    def _save_prefs(self):
        data = dict(self._prefs)
        # only shortcuts the user changed are stored, so new defaults reach old installs
        data['hotkeys'] = {k: v for k, v in (self._prefs.get('hotkeys') or {}).items() if DEFAULT_HOTKEYS.get(k) != v}
        data['hotkeysGlobal'] = {k: v for k, v in (self._prefs.get('hotkeysGlobal') or {}).items()
                                 if bool(HOTKEYS_GLOBAL.get(k)) != v}
        self.settings.setValue('prefs', json.dumps(data, ensure_ascii=False))
        self.settings.sync()

    def _get_prefs(self):
        return self._prefs

    prefs = Property('QVariantMap', _get_prefs, notify=prefsChanged)

    @Slot(str, 'QVariant')
    def setPref(self, key, value):
        if hasattr(value, 'toVariant'):
            value = value.toVariant()
        if self._prefs.get(key) == value:
            return
        self._prefs[key] = value
        self._save_prefs()
        self.prefsChanged.emit()
        if key == 'hwDecode' and self.cap.running and not self._recording:
            self._restart_capture()
        if key == 'audioDevice' and not self._recording and (self._preview_on or self.cap.running):
            self._restart_capture()

    # ================================================================ device
    def _on_connected(self, info):
        self._info = dict(info)
        self._connected = True
        self.infoChanged.emit()
        self.connectedChanged.emit()
        self._curve_pending = True      # the camera has whatever curve was written last (maybe by the official app)
        threading.Thread(target=self._load_modes, args=(info.get('model') or 'Insta360 Link',), daemon=True).start()
        if self._prefs.get('startupImage') and self._prefs.get('startupValues'):
            self._startup_left = 3
            self._cApplyImage.emit(self._prefs['startupValues'])
            self._startup_timer.start()

    def _check_startup(self):
        """Did the camera take the saved picture? Right after it starts it may miss some of it: send it again."""
        if not self._startup_left:
            return
        want = self._prefs.get('startupValues') or {}
        missed = [k for k, v in want.items() if self._cam.get(k, v) != v and not (
            want.get(k + 'Auto') is True or k in ('iso', 'shutter') and want.get('aeAuto', True))]
        self._startup_left = self._startup_left - 1 if missed else 0
        if self._startup_left:
            self._cApplyImage.emit(want)
            self._startup_timer.start()

    def _on_disconnected(self):
        self._startup_left = 0
        self._connected = False
        self.connectedChanged.emit()
        self.cap.stop()

    def _load_modes(self, model):
        modes = []
        for _ in range(3):
            modes = ffcapture.list_video_modes(model)
            if modes:
                break
            time.sleep(1)
        QTimer.singleShot(0, self, lambda: self._set_modes(modes))

    def _set_modes(self, modes):
        self._modes = modes
        h264 = [m for m in modes if m.codec == 'h264'] or [m for m in modes if m.codec == 'mjpeg']
        seen, out = set(), []
        for m in sorted(h264, key=lambda m: (-(m.width * m.height), m.width)):
            label = _res_label(m.width, m.height)
            ratio = _ratio_of(m.width, m.height)
            if (ratio, label) in seen or m.height == 1088 or m.width == 1088:
                continue
            seen.add((ratio, label))
            fps = [f for f in (60, 50, 30, 25, 24) if f <= m.max_fps + 0.5]
            out.append({'ratio': ratio, 'res': label, 'w': m.width, 'h': m.height, 'fps': fps,
                        'codec': m.codec})
        self._formats = out
        cur = next((f for f in out if f['w'] == self._format.get('w') and f['h'] == self._format.get('h')), None)
        if cur is None and out:
            best = next((f for f in out if f['w'] == 1920 and f['h'] == 1080), out[0])
            self._format = {'w': best['w'], 'h': best['h'], 'fps': 30 if 30 in best['fps'] else best['fps'][-1]}
        elif cur and self._format.get('fps') not in cur['fps']:
            # the camera may drop high frame rates (compatibility mode off): take the closest one it has
            want = self._format.get('fps', 30)
            self._format = {**self._format, 'fps': min(cur['fps'], key=lambda f: (f > want, abs(f - want)))}
        self.formatsChanged.emit()
        self._refresh_audio_devices()           # the camera's microphone shows up together with the camera
        if self._preview_on and self._connected and not self._recording:
            self._restart_capture()
        QTimer.singleShot(3000, self.refreshAudioDevices)      # ...or a moment later

    def _get_connected(self):
        return self._connected

    connected = Property(bool, _get_connected, notify=connectedChanged)

    def _get_info(self):
        return {**self._info, 'appVersion': VERSION}

    info = Property('QVariantMap', _get_info, notify=infoChanged)

    def _on_state(self, delta):
        changed = [k for k, v in delta.items() if _image_key(k) and self._cam.get(k) != v]
        self._cam.update(delta)
        self.camChanged.emit()
        if getattr(self, '_curve_pending', False) and 'aeAuto' in self._cam:
            # once the exposure mode is known after connecting: put our saved curve back, so the camera matches
            # the editor (the curve works in manual exposure; switching to manual sends it too, see setValue)
            self._curve_pending = False
            if self._cam['aeAuto'] is False and self._prefs.get('curve'):
                self._cSetCurve.emit(list(self._prefs['curve']))
        if self._prefs.get('startupImage') and changed and not self._startup_left:
            # only what has really changed: a value the camera refused on start stays saved
            now = self._startup_values()
            values = {**now, **(self._prefs.get('startupValues') or {}), **{k: now[k] for k in changed if k in now}}
            if now.get('aeAuto', True):
                values = {k: v for k, v in values.items() if k not in ('iso', 'shutter')}
            if values != self._prefs.get('startupValues'):
                self._prefs['startupValues'] = values
                self._save_prefs()

    def _startup_values(self):
        """Picture settings to restore; ISO and shutter only in manual exposure (in auto they change all the time)."""
        auto = self._cam.get('aeAuto', True)
        return {k: v for k, v in self._cam.items() if _image_key(k) and not (auto and k in ('iso', 'shutter'))}

    def _get_cam(self):
        return self._cam

    cam = Property('QVariantMap', _get_cam, notify=camChanged)

    # ================================================================ controls
    @Slot(str, int)
    def setValue(self, key, value):
        self._picture_touched(key)
        self._cSetValue.emit(key, int(value))
        if key == 'aeAuto' and not value and self._prefs.get('curve'):
            self._cSetCurve.emit(list(self._prefs['curve']))   # the curve works in manual exposure

    @Slot(str, bool)
    def setAuto(self, key, on):
        self._picture_touched(key)
        self._cSetAuto.emit(key, bool(on))

    @Slot()
    def resetImage(self):
        self._startup_left = 0
        self._cResetImage.emit()

    def _picture_touched(self, key):
        if _image_key(key):
            self._startup_left = 0      # the user's own choice wins over the saved picture

    @Slot(bool)
    def setStartupImage(self, on):
        self._startup_left = 0
        self._prefs['startupImage'] = bool(on)
        if on:
            self._prefs['startupValues'] = self._startup_values()
        self._save_prefs()
        self.prefsChanged.emit()

    def _zoom_factor(self):
        return max(1.0, self._cam.get('zoom', 100) / 100.0)

    def _fov(self):
        w, h = self._format.get('w', 16), self._format.get('h', 9)
        vfov = VFOV / self._zoom_factor()
        if w < h:   # portrait crop of the landscape sensor
            vfov = VFOV * (16 / 9) / self._zoom_factor() * 0.9
        return vfov * w / h, vfov

    def _mirror(self):
        return -1 if self._cam.get('flip') is True else 1       # in a mirrored picture left and right swap

    @Slot()
    def dragBegin(self):
        self._cSync.emit()

    @Slot(float, float)
    def dragTo(self, dx, dy):
        """dx, dy: drag distance as a fraction of the picture width / height."""
        hfov, vfov = self._fov()
        sign = -1 if self._prefs.get('invertDrag') else 1
        self._cMoveBy.emit(-sign * self._mirror() * dx * hfov, sign * dy * vfov)

    @Slot()
    def dragEnd(self):
        self._cEndGesture.emit()

    @Slot(float, float)
    def aimAt(self, fx, fy):
        """Turn so that the point (fx, fy) in [-0.5, 0.5] becomes the centre."""
        hfov, vfov = self._fov()
        self._cSync.emit()
        self._cMoveBy.emit(self._mirror() * fx * hfov, -fy * vfov)
        self._cEndGesture.emit()

    @Slot(float, float)
    def jog(self, x, y):
        z = self._zoom_factor()
        self._cJog.emit(x * JOG_SPEED / z, -y * JOG_SPEED / z)

    @Slot()
    def stopJog(self):
        self._cJog.emit(0.0, 0.0)

    @Slot(int)
    def zoomBy(self, steps):
        r = self._info.get('ranges', {}).get('zoom', {'min': 100, 'max': 400})
        v = max(r['min'], min(r['max'], int(self._cam.get('zoom', 100)) + steps * 10))
        self._cam['zoom'] = v
        self.camChanged.emit()
        self._cSetValue.emit('zoom', v)

    @Slot()
    def resetView(self):
        self._cReset.emit()

    @Slot(str, bool)
    def setFlag(self, key, on):
        """Camera feature switches: hdr, aiZoom, smartAdjust, tapTracking, autoTracking, lockVertical,
        verticalMode (restarts the camera), gestureTracking / gestureZoom / gestureWhiteboard."""
        self._cSetFlag.emit(key, bool(on))
        if key == 'verticalMode':
            self.toast.emit('cameraRestart', 'info', '')

    @Slot('QVariant')
    def setCurve(self, points):
        if hasattr(points, 'toVariant'):
            points = points.toVariant()
        points = curve_points(points)
        self._prefs['curve'] = points
        self._save_prefs()
        self.prefsChanged.emit()
        self._cSetCurve.emit(points)

    @Slot()
    def factoryReset(self):
        """Camera back to factory settings (as the official app does it); the camera restarts."""
        self._startup_left = 0
        self._prefs.pop('curve', None)
        self._save_prefs()
        self.prefsChanged.emit()
        restarts = self._cam.get('verticalMode') is True
        self._cFactoryReset.emit()
        self.toast.emit('cameraRestart' if restarts else 'resetDone', 'info', '')

    @Slot(str)
    def setMode(self, name):
        """Camera mode: normal, tracking, whiteboard, overhead, deskview. Picking the active one turns it off."""
        if self._cam.get('mode') == name:
            name = 'normal'
        self._cSetMode.emit(name)

    # ================================================================ presets
    def _get_presets(self):
        return self._presets

    presets = Property('QVariantList', _get_presets, notify=presetsChanged)

    def _save_presets(self):
        self.settings.setValue('presets', json.dumps(self._presets, ensure_ascii=False))
        self.presetsChanged.emit()

    def _scene_state(self):
        """What a scene remembers: position and zoom, camera mode, picture settings and the tone curve."""
        return {'pan': self._cam.get('pan', 0), 'tilt': self._cam.get('tilt', 0), 'zoom': self._cam.get('zoom', 100),
                'mode': self._cam.get('mode') or 'normal',
                'image': {k: v for k, v in self._cam.items() if _image_key(k)},
                'curve': self._prefs.get('curve') or [[0.0, 0.0], [1.0, 1.0]]}

    @Slot(str)
    def addPreset(self, name):
        n = len(self._presets) + 1
        self._presets.append({'name': name or f'{n}', **self._scene_state()})
        self._save_presets()

    @Slot(int)
    def applyPreset(self, i):
        if not 0 <= i < len(self._presets):
            return
        p = self._presets[i]
        mode = p.get('mode')            # scenes from before 1.5 keep only the position
        if mode and mode != (self._cam.get('mode') or 'normal'):
            self._cSetMode.emit(mode)
        if p.get('image'):
            self._startup_left = 0
            self._cApplyImage.emit(p['image'])
            if p['image'].get('aeAuto') is False and p.get('curve'):
                self.setCurve(p['curve'])
        if not mode or mode == 'normal':
            self._cGoTo.emit(float(p['pan']), float(p['tilt']), int(p['zoom']))

    @Slot(int)
    def updatePreset(self, i):
        if 0 <= i < len(self._presets):
            self._presets[i].update(self._scene_state())
            self._save_presets()

    @Slot(int, str)
    def renamePreset(self, i, name):
        if 0 <= i < len(self._presets) and name.strip():
            self._presets[i]['name'] = name.strip()
            self._save_presets()

    @Slot(int)
    def removePreset(self, i):
        if 0 <= i < len(self._presets):
            self._presets.pop(i)
            self._save_presets()

    # ================================================================ preview / capture
    @Slot(QObject)
    def addVideoSink(self, sink):
        if isinstance(sink, QVideoSink):
            self.cap.add_sink(sink)

    @Slot(QObject)
    def removeVideoSink(self, sink):
        if isinstance(sink, QVideoSink):
            self.cap.remove_sink(sink)

    @Slot(bool)
    def setWindowVisible(self, visible):
        """Skip decoding while nobody can see the picture."""
        self._visible = bool(visible)
        self.cap.preview = self._preview_on and self._visible

    def _audio_name(self):
        if not self._audio_devices:
            return None
        want = self._prefs.get('audioDevice') or ''
        if want == '-':
            return None
        if want in self._audio_devices:
            return want
        return next((d for d in self._audio_devices if 'insta360' in d.lower()), None)

    def _refresh_audio_devices(self):
        try:
            self._audio_devices = [d.name for d in uvc.list_audio_devices()]
        except Exception:
            self._audio_devices = []
        self.micChanged.emit()

    def _restart_capture(self):
        if not self._connected or not self._format:
            return
        fmt = next((f for f in self._formats if f['w'] == self._format['w'] and f['h'] == self._format['h']), None)
        codec = fmt['codec'] if fmt else 'h264'
        cfg = CaptureConfig(self._info.get('model') or 'Insta360 Link', self._audio_name(),
                            self._format['w'], self._format['h'], self._format['fps'], codec,
                            bool(self._prefs.get('hwDecode', True)))
        self.cap.preview = self._preview_on and self._visible
        self._set_stream('opening')
        self.cap.start(cfg)

    def _set_stream(self, state, error=''):
        self._stream_state, self._stream_error = state, error
        self.streamChanged.emit()

    def _on_opened(self, info):
        self._stream_info = dict(info)
        self._set_stream('live')

    def _on_closed(self, error, gen):
        if gen != self.cap.gen:
            return
        if self._recording:
            self._recording = False
            self.recordingChanged.emit()
        if error and self._connected:
            busy = 'I/O' in error or 'busy' in error.lower() or 'error' in error.lower()
            self._set_stream('error', 'busy' if busy else error)
        elif self._stream_state != 'opening':
            self._set_stream('idle')

    def _get_preview_on(self):
        return self._preview_on

    previewOn = Property(bool, _get_preview_on, notify=previewChanged)

    def _get_stream_state(self):
        return self._stream_state

    streamState = Property(str, _get_stream_state, notify=streamChanged)

    def _get_stream_error(self):
        return self._stream_error

    streamError = Property(str, _get_stream_error, notify=streamChanged)

    def _get_stream_info(self):
        return self._stream_info

    streamInfo = Property('QVariantMap', _get_stream_info, notify=streamChanged)

    @Slot()
    def togglePreview(self):
        self.setPreview(not self._preview_on)

    @Slot(bool)
    def setPreview(self, on):
        if on == self._preview_on:
            return
        self._preview_on = on
        self.previewChanged.emit()
        if on:
            self.cap.preview = self._visible
            if not self.cap.running:
                self._restart_capture()
        elif self._recording:
            self.cap.preview = False      # keep recording, stop drawing
        else:
            self.cap.stop()
            self._set_stream('idle')

    @Slot()
    def retry(self):
        self._restart_capture()

    # ================================================================ formats
    def _get_formats(self):
        return self._formats

    formats = Property('QVariantList', _get_formats, notify=formatsChanged)

    def _get_format(self):
        f = dict(self._format)
        f['ratio'] = _ratio_of(f.get('w', 16), f.get('h', 9))
        f['res'] = _res_label(f.get('w', 1920), f.get('h', 1080))
        return f

    format = Property('QVariantMap', _get_format, notify=formatsChanged)

    @Slot(int, int, int)
    def setFormat(self, w, h, fps):
        if self._recording:
            return
        new = {'w': w, 'h': h, 'fps': fps}
        if new == self._format:
            return
        self._format = new
        self._prefs['format'] = new
        self._save_prefs()
        self.formatsChanged.emit()
        if self._preview_on or self.cap.running:
            self._restart_capture()

    # ================================================================ microphone
    def _get_mic_on(self):
        return self._mic_on

    micOn = Property(bool, _get_mic_on, notify=micChanged)

    def _get_audio_devices(self):
        return self._audio_devices

    audioDevices = Property('QStringList', _get_audio_devices, notify=micChanged)

    def _get_audio_device(self):
        return self._audio_name() or ''

    audioDevice = Property(str, _get_audio_device, notify=micChanged)

    @Slot()
    def toggleMic(self):
        self._mic_on = not self._mic_on
        self.cap.muted = not self._mic_on
        self._prefs['micOn'] = self._mic_on
        self._save_prefs()
        self.micChanged.emit()

    @Slot(str)
    def setAudioDevice(self, name):
        self.setPref('audioDevice', name)
        self.micChanged.emit()

    @Slot()
    def refreshAudioDevices(self):
        self._refresh_audio_devices()
        if self.cap.running and not self._recording and self.cap.cfg.audio != self._audio_name():
            self._restart_capture()     # the microphone in use came or went

    def _on_level(self, v):
        self._audio_level = v
        self.audioLevelChanged.emit()

    def _get_level(self):
        return self._audio_level

    audioLevel = Property(float, _get_level, notify=audioLevelChanged)

    # ================================================================ recording
    def _get_recording(self):
        return self._recording

    recording = Property(bool, _get_recording, notify=recordingChanged)

    def _get_rec_paused(self):
        return self._recording and getattr(self, '_rec_paused', False)

    recordPaused = Property(bool, _get_rec_paused, notify=recordingChanged)

    @Slot()
    def togglePause(self):
        if not self._recording:
            return
        self._rec_paused = not getattr(self, '_rec_paused', False)
        self.cap.set_paused(self._rec_paused)
        self.recordingChanged.emit()

    def _get_rec_seconds(self):
        return self._rec_seconds

    recordSeconds = Property(float, _get_rec_seconds, notify=recordStatsChanged)

    def _get_rec_mb(self):
        return self._rec_mb

    recordMegabytes = Property(float, _get_rec_mb, notify=recordStatsChanged)

    def _new_path(self, key, ext):
        """A free file name in the folder from prefs; None (and a message) when the folder can't be used."""
        folder = self._prefs.get(key) or '.'
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError:
            self.toast.emit('folderFailed', 'error', '')
            return None
        base = os.path.join(folder, f'Link Studio {_stamp()}')
        path, n = f'{base}.{ext}', 1
        while path in self._used_paths or os.path.exists(path):     # several within one second
            n += 1
            path = f'{base} ({n}).{ext}'
        self._used_paths.add(path)
        return path

    @Slot()
    def toggleRecording(self):
        if self._recording:
            self.cap.stop_recording()
            return
        if not self._connected:
            return
        ext = self._prefs.get('recordFormat') or 'mkv'
        path = self._new_path('recordDir', ext if ext in recorder.CONTAINERS else 'mkv')
        if not path:
            return
        if not self.cap.running:
            self._restart_capture()
        self.cap.split_seconds = int(self._prefs.get('recordSplitMin') or 0) * 60
        self._rec_limit_hit = False
        self.cap.start_recording(path, self._prefs.get('audioCodec', 'aac'))
        self._recording = True
        self._rec_paused = False
        self._rec_seconds = self._rec_mb = 0.0
        self.recordingChanged.emit()
        self.recordStatsChanged.emit()

    def _on_rec_started(self, path):
        self._rec_path = path
        self._prefs['activeRecording'] = path
        self._save_prefs()

    def _on_rec_stopped(self, path, ok):
        self._recording = False
        self._rec_paused = False
        self.recordingChanged.emit()
        # a file that could not be finished (disk full...) gets another try on the next start
        self._prefs['activeRecording'] = '' if ok or not os.path.exists(path) else path
        self._save_prefs()
        if not self._preview_on and self.cap.running:
            self.cap.stop()
            self._set_stream('idle')
        if ok and path:
            self.toast.emit('recordSaved', 'info', path)
        elif not ok:
            self.toast.emit('recordFailed', 'error', '')

    def _on_rec_stats(self, sec, mb):
        self._rec_seconds, self._rec_mb = sec, mb
        self.recordStatsChanged.emit()
        limit = int(self._prefs.get('recordLimitMin') or 0) * 60
        if limit and sec >= limit and self._recording and not getattr(self, '_rec_limit_hit', False):
            self._rec_limit_hit = True      # timer: stop by itself
            self.cap.stop_recording()

    def _on_rec_part(self, done, path):
        self._rec_path = path
        self._prefs['activeRecording'] = path   # only the open part can need a repair
        self._save_prefs()

    def _repair_unfinished(self):
        path = self._prefs.get('activeRecording') or ''
        if not path:
            return
        tries = int(self._prefs.get('repairTries') or 0)
        if not os.path.exists(path) or tries >= 2:
            self._repair_over(path)
            return
        self._prefs['repairTries'] = tries + 1      # closing the app in the middle leaves it for the next start
        self._save_prefs()

        def done(ok):
            self._repair_over(path)
            self.toast.emit('recordRepaired' if ok else 'recordRepairFailed', 'info' if ok else 'error', path)

        def work():
            ok = recorder.repair(path)
            QTimer.singleShot(0, self, lambda: done(ok))
        threading.Thread(target=work, daemon=True).start()

    def _repair_over(self, path):
        self._prefs['repairTries'] = 0
        if self._prefs.get('activeRecording') == path:      # not a recording started meanwhile
            self._prefs['activeRecording'] = ''
        self._save_prefs()

    # ================================================================ screenshot
    @Slot()
    def screenshot(self):
        vf = self.cap.last_frame
        if vf is None or not self.cap.running:
            self.toast.emit('noPicture', 'error', '')
        elif self.cap.preview:
            self._save_screenshot(vf)
        else:                               # nobody watches, so the last decoded frame is old: ask for a fresh one
            self.cap.request_snapshot()

    def _save_screenshot(self, vf):
        path = self._new_path('screenshotDir', 'png')
        if not path:
            return
        img = vf.toImage()

        def work():
            ok = img.save(path, 'PNG')
            QTimer.singleShot(0, self, lambda: self.toast.emit('screenshotSaved' if ok else 'screenshotFailed',
                                                              'info' if ok else 'error', path if ok else ''))
        threading.Thread(target=work, daemon=True).start()

    # ================================================================ files
    @Slot(str)
    def reveal(self, path):
        if os.path.isfile(path):
            subprocess.Popen(['explorer', '/select,', os.path.normpath(path)])
        elif os.path.isdir(path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    @Slot(str)
    def openFolder(self, key):
        folder = self._prefs.get(key) or ''
        if folder:
            try:
                os.makedirs(folder, exist_ok=True)
            except OSError:
                self.toast.emit('folderFailed', 'error', '')
                return
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    @Slot(str, str)
    def setFolder(self, key, url):
        path = QUrl(url).toLocalFile() if url.startswith('file:') else url
        if path:
            self.setPref(key, os.path.normpath(path))

    # ================================================================ hotkeys
    def _apply_hotkeys(self):
        # in-app shortcuts are registered only while one of our windows is in front, so Alt+Left etc. keep
        # working in other programs
        active = self.app.applicationState() == Qt.ApplicationActive
        glob = self._prefs.get('hotkeysGlobal') or {}
        keys = {a: s for a, s in (self._prefs.get('hotkeys') or {}).items() if active or glob.get(a)}
        failed = self.hotkeys.apply(keys)
        if active or set(failed) - set(self._hotkey_failed):
            self._hotkey_failed = failed
        else:   # in the background in-app keys aren't registered: keep their last known state
            self._hotkey_failed = [a for a in self._hotkey_failed if not glob.get(a)] + failed
        self.hotkeysChanged.emit()

    def _on_app_state(self, state):
        if not self._hotkeys_suspended:
            self._apply_hotkeys()

    def _get_hotkey_failed(self):
        return self._hotkey_failed

    hotkeyConflicts = Property('QStringList', _get_hotkey_failed, notify=hotkeysChanged)

    @Slot(str, str)
    def setHotkey(self, action, seq):
        hk = dict(self._prefs.get('hotkeys') or {})
        hk[action] = seq
        self._prefs['hotkeys'] = hk
        self._save_prefs()
        self.prefsChanged.emit()
        self._apply_hotkeys()

    @Slot(str, bool)
    def setHotkeyGlobal(self, action, on):
        hg = dict(self._prefs.get('hotkeysGlobal') or {})
        hg[action] = bool(on)
        self._prefs['hotkeysGlobal'] = hg
        self._save_prefs()
        self.prefsChanged.emit()
        self._apply_hotkeys()

    @Slot()
    def resetHotkeys(self):
        self._prefs['hotkeys'] = dict(DEFAULT_HOTKEYS)
        self._prefs['hotkeysGlobal'] = {a: bool(HOTKEYS_GLOBAL.get(a)) for a in DEFAULT_HOTKEYS}
        self._save_prefs()
        self.prefsChanged.emit()
        self._apply_hotkeys()

    @Slot(int, result=str)
    def keyName(self, scan_code):
        """Name of a key by its place on the keyboard: in the Russian layout Qt reports the F key as "А"."""
        return key_name(scan_code)

    @Slot()
    def suspendHotkeys(self):
        """While the user types a new shortcut, the old ones must not fire."""
        self._hotkeys_suspended = True
        self.hotkeys.clear()

    @Slot()
    def resumeHotkeys(self):
        self._hotkeys_suspended = False
        self._apply_hotkeys()

    def _on_hotkey(self, action):
        step = 1.5 / self._zoom_factor()
        moves = {'gimbalUp': (0, step), 'gimbalDown': (0, -step), 'gimbalLeft': (-step, 0), 'gimbalRight': (step, 0)}
        if action in moves:
            # held keys repeat: keep stepping from the last target, not from the lagging live position
            now = time.monotonic()
            if now - self._hk_time > 0.6:
                self._hk_target = (float(self._cam.get('pan', 0)), float(self._cam.get('tilt', 0)))
            self._hk_time = now
            dx, dy = moves[action]
            # stop at the camera's limits, so that turning back answers at once
            self._hk_target = tuple(
                max(r['min'], min(r['max'], v)) for v, r in (
                    (self._hk_target[i] + d, self._info.get('ranges', {}).get(k, {'min': -145, 'max': 145}))
                    for i, (k, d) in enumerate((('pan', dx), ('tilt', dy)))))
            self._cMoveTo.emit(*self._hk_target)
            return
        if action in HOTKEY_MODES:
            if self._connected:
                self.setMode(HOTKEY_MODES[action])
        elif action.startswith('preset') and action[6:].isdigit():
            self.applyPreset(int(action[6:]) - 1)
        elif action == 'miniBar':
            self.miniRequested.emit()
        elif action == 'pip':
            self.pipRequested.emit()
        elif action == 'gimbalReset':
            self.resetView()
        elif action == 'zoomIn':
            self.zoomBy(2)
        elif action == 'zoomOut':
            self.zoomBy(-2)
        elif action == 'screenshot':
            self.screenshot()
        elif action == 'record':
            self.toggleRecording()
        elif action == 'pauseRecord':
            self.togglePause()
        elif action == 'preview':
            self.togglePreview()
        elif action == 'showWindow':
            self.showWindowRequested.emit()

    # ================================================================ phone remote
    def _start_remote(self):
        if not self._prefs.get('remoteToken'):
            self._prefs['remoteToken'] = secrets.token_urlsafe(12)
            self._save_prefs()
        ok = self.remote.start(self._prefs['remoteToken'], int(self._prefs.get('remotePort') or 8360))
        if ok and self.remote.port != self._prefs.get('remotePort'):
            self._prefs['remotePort'] = self.remote.port
            self._save_prefs()
        self._push_remote()
        return ok

    def _get_remote_on(self):
        return self.remote.running

    remoteOn = Property(bool, _get_remote_on, notify=remoteChanged)

    def _get_remote_url(self):
        return self.remote.url()

    remoteUrl = Property(str, _get_remote_url, notify=remoteChanged)

    def _get_remote_qr(self):
        url = self.remote.url()
        if not url:
            return []
        import segno
        return [''.join('1' if v else '0' for v in row) for row in segno.make(url, error='m').matrix]

    remoteQr = Property('QStringList', _get_remote_qr, notify=remoteChanged)

    @Slot()
    def refreshRemote(self):
        """The PC's address may have changed since the remote was started (Wi-Fi came up later, another network)."""
        self.remoteChanged.emit()

    @Slot(bool)
    def setRemote(self, on):
        self._prefs['remoteOn'] = bool(on)
        self._save_prefs()
        if on and not self.remote.running:
            if not self._start_remote():
                self.toast.emit('remoteFailed', 'error', '')
        elif not on:
            self.remote.stop()
            self._push_remote()
        self.remoteChanged.emit()

    def _push_remote(self):
        live = self.remote.running and self._preview_on and self._stream_state == 'live'
        if live and not self.remote.video.live:
            self._video_id += 1         # a new stream: the page reconnects when it sees a new number
        self.remote.video.live = live
        self.cap.remote_feed = self.remote.video if live else None
        if not self.remote.running:
            return
        self.remote.set_state({
            'connected': self._connected, 'mode': self._cam.get('mode') or 'normal',
            'zoom': self._cam.get('zoom', 100), 'flip': self._cam.get('flip') is True,
            'recording': self._recording, 'preview': live, 'video': self._video_id, 'paused': self.recordPaused, 'seconds': self._rec_seconds,
            'scenes': [p.get('name', '') for p in self._presets], 'lang': self._prefs.get('lang', 'ru')})

    def _on_remote(self, c):
        cmd = c.get('cmd')
        if cmd == 'jog':
            try:
                x, y = float(c.get('x', 0)), float(c.get('y', 0))
            except (TypeError, ValueError):
                return
            self.jog(max(-1.0, min(1.0, x)), max(-1.0, min(1.0, y)))
            self._jog_watch.start()
            return
        if cmd == 'stopJog':
            self._jog_watch.stop()
            self.stopJog()
        elif not self._connected:
            return
        elif cmd == 'mode' and c.get('name') in ('tracking', 'whiteboard', 'overhead', 'deskview'):
            self.setMode(c['name'])
        elif cmd == 'scene' and isinstance(c.get('i'), int):
            self.applyPreset(c['i'])
        elif cmd == 'zoom' and isinstance(c.get('steps'), int):
            self.zoomBy(max(-5, min(5, c['steps'])))
        elif cmd == 'reset':
            self.resetView()
        elif cmd == 'flip':
            self.setFlag('flip', bool(c.get('on')))
        elif cmd == 'record':
            self.toggleRecording()
        elif cmd == 'pause':
            self.togglePause()

    # ================================================================ window
    @Slot(QObject, bool)
    def styleWindow(self, window, dark):
        """Native title bar in the app's colours (Windows 11)."""
        try:
            hwnd = int(window.winId())
            val = ctypes.c_int(1 if dark else 0)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), 4)
            color = ctypes.c_uint(0x00242120 if dark else 0x00F7F5F3)   # COLORREF (BGR)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(color), 4)
            if window.color().alpha() == 255:
                # while a resize outruns the renderer, Windows fills the new strip with the class brush
                # (white by default): make it the window's own colour
                bg = window.color()
                brush = ctypes.windll.gdi32.CreateSolidBrush(bg.red() | bg.green() << 8 | bg.blue() << 16)
                set_class = ctypes.windll.user32.SetClassLongPtrW
                set_class.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
                set_class.restype = ctypes.c_void_p
                old = set_class(hwnd, -10, brush)      # GCLP_HBRBACKGROUND
                if old and old != getattr(self, '_bg_brush', None) and old > 64:
                    ctypes.windll.gdi32.DeleteObject(ctypes.c_void_p(old))
                self._bg_brush = brush
                self.hotkeys.erase_brushes[hwnd] = brush
        except Exception:
            pass

    # ================================================================ updates
    updateChanged = Signal()

    def _check_update(self, manual=False):
        """Asks GitHub for a newer release. At start quietly; by the button it also says "up to date" or "failed"."""
        if manual:
            self._update_state, self._update_status = 'checking', ''
            self.updateChanged.emit()

        def run():
            try:
                found, status = updater.check(VERSION, updater.kind()), 'latest'
            except Exception as e:          # offline, GitHub down, rate limit
                print('update check failed:', e)
                found, status = None, 'failed'
            QTimer.singleShot(0, self, lambda: self._on_update_checked(found, status, manual))
        threading.Thread(target=run, daemon=True).start()

    def _on_update_checked(self, found, status, manual):
        if self._update_state in ('downloading', 'installing'):
            return
        if manual:
            self._update_state = ''
        if found:
            self._update, self._update_status = found, ''
        elif manual:
            self._update_status = status
        self.updateChanged.emit()

    @Slot()
    def checkUpdate(self):
        if updater.kind() and not self._update_state:
            self._check_update(manual=True)

    def _get_update_notes(self):
        return self._update.get('notes', '') if self._update else ''

    def _get_update_status(self):
        return self._update_status

    def _get_can_update(self):
        return bool(updater.kind())

    updateNotes = Property(str, _get_update_notes, notify=updateChanged)
    updateStatus = Property(str, _get_update_status, notify=updateChanged)      # '' | 'latest' | 'failed'
    canUpdate = Property(bool, _get_can_update, constant=True)

    def _get_update_version(self):
        return self._update['version'] if self._update else ''

    def _get_update_state(self):
        return self._update_state

    def _get_update_progress(self):
        return self._update_progress

    updateVersion = Property(str, _get_update_version, notify=updateChanged)
    updateState = Property(str, _get_update_state, notify=updateChanged)
    updateProgress = Property(float, _get_update_progress, notify=updateChanged)

    @Slot()
    def installUpdate(self):
        if not self._update or self._update_state or self._recording:
            return
        info = self._update
        new_file = updater.download_path(info)
        self._update_state, self._update_progress = 'downloading', 0.0
        self.updateChanged.emit()

        def progress(p):
            QTimer.singleShot(0, self, lambda: self._on_update_progress(p))

        def run():
            try:
                updater.download(info, new_file, progress)
                ok = True
            except Exception as e:
                print('update download failed:', e)
                ok = False
            QTimer.singleShot(0, self, lambda: self._on_update_downloaded(ok, new_file))
        threading.Thread(target=run, daemon=True).start()

    def _on_update_progress(self, p):
        if self._update_state == 'downloading':
            self._update_progress = p
            self.updateChanged.emit()

    def _on_update_downloaded(self, ok, new_file):
        if ok and self._recording:          # a recording started meanwhile: install after it
            ok = False
        if ok:
            self._update_state = 'installing'
            self.updateChanged.emit()
            args = [f'--updated={VERSION}'] + (['--tray'] if not self._visible else [])
            try:
                updater.install(self._update, new_file, args)
            except Exception as e:          # a folder we may not write to, a damaged zip...
                print('update install failed:', e)
                QDesktopServices.openUrl(QUrl(self._update['page']))
                ok = False
        if not ok:
            try:
                os.remove(new_file)
            except OSError:
                pass
            self._update_state = ''
            self.updateChanged.emit()
            self.toast.emit('updateFailed', 'error', '')
            return
        self.app.quit()

    # ================================================================ autostart
    _RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'

    @staticmethod
    def _autostart_command():
        if '__compiled__' in globals():          # the built exe (sys.argv[0] is the onefile .exe, not the cache)
            return f'"{updater.exe_path()}" --tray'
        pyw = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
        return f'"{pyw if os.path.exists(pyw) else sys.executable}" -m link_studio --tray'

    def _get_autostart(self):
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._RUN_KEY) as k:
                return bool(winreg.QueryValueEx(k, 'Link Studio')[0])
        except OSError:
            return False

    @Slot(bool)
    def setAutostart(self, on):
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, 'Link Studio', 0, winreg.REG_SZ, self._autostart_command())
            else:
                try:
                    winreg.DeleteValue(k, 'Link Studio')
                except OSError:
                    pass
        self.autostartChanged.emit()

    autostartChanged = Signal()
    autostart = Property(bool, _get_autostart, notify=autostartChanged)

    @Slot()
    def dumpXu(self):
        self._cDumpXu.emit()

    @Slot()
    def quit(self):
        self.app.quit()

    def shutdown(self):
        self.remote.stop()
        if self._recording:
            self.cap.stop_recording()
            time.sleep(0.3)
        self.cap.stop()
        if self._recording and self.cap.last_rec_ok and not self.cap.recording:
            # closed properly; the signal that says so won't be delivered any more
            self._prefs['activeRecording'] = ''
            self._save_prefs()
        self._cShutdown.emit()
        self._cthread.quit()
        self._cthread.wait(3000)
