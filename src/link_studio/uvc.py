"""Camera control through DirectShow / Kernel Streaming (IKsControl).

Standard UVC controls (pan/tilt/zoom/focus, picture settings) and the three
Insta360 extension units are all reached through one IKsControl interface.
All calls must happen on the thread that created the object (COM apartment).
"""
from __future__ import annotations

import ctypes
import struct
from ctypes import POINTER, Structure, byref, c_long, c_ulong, c_void_p, sizeof
from dataclasses import dataclass

import comtypes
from comtypes import COMMETHOD, GUID, HRESULT, IUnknown, CoCreateInstance, CLSCTX_INPROC_SERVER
from comtypes.automation import VARIANT


# ---------------------------------------------------------------- COM interfaces
class IPropertyBag(IUnknown):
    _iid_ = GUID('{55272A00-42CB-11CE-8135-00AA004BB851}')
    _methods_ = [COMMETHOD([], HRESULT, 'Read', (['in'], ctypes.c_wchar_p), (['in'], c_void_p), (['in'], c_void_p))]


class IMoniker(IUnknown):
    _iid_ = GUID('{0000000f-0000-0000-C000-000000000046}')
    _methods_ = [
        COMMETHOD([], HRESULT, 'GetClassID', (['out'], POINTER(GUID))),
        COMMETHOD([], HRESULT, 'IsDirty'),
        COMMETHOD([], HRESULT, 'Load', (['in'], c_void_p)),
        COMMETHOD([], HRESULT, 'Save', (['in'], c_void_p), (['in'], c_long)),
        COMMETHOD([], HRESULT, 'GetSizeMax', (['in'], c_void_p)),
        COMMETHOD([], HRESULT, 'BindToObject', (['in'], c_void_p), (['in'], c_void_p), (['in'], POINTER(GUID)),
                  (['out'], POINTER(POINTER(IUnknown)))),
        COMMETHOD([], HRESULT, 'BindToStorage', (['in'], c_void_p), (['in'], c_void_p), (['in'], POINTER(GUID)),
                  (['out'], POINTER(POINTER(IUnknown)))),
    ]


class IEnumMoniker(IUnknown):
    _iid_ = GUID('{00000102-0000-0000-C000-000000000046}')
    _methods_ = [COMMETHOD([], HRESULT, 'Next', (['in'], c_ulong), (['out'], POINTER(POINTER(IMoniker))),
                           (['out'], POINTER(c_ulong)))]


class ICreateDevEnum(IUnknown):
    _iid_ = GUID('{29840822-5B84-11D0-BD3B-00A0C911CE86}')
    _methods_ = [COMMETHOD([], HRESULT, 'CreateClassEnumerator', (['in'], POINTER(GUID)),
                           (['out'], POINTER(POINTER(IEnumMoniker))), (['in'], c_ulong))]


class IKsTopologyInfo(IUnknown):
    _iid_ = GUID('{720D4AC0-7533-11D0-A5D6-28DB04C10000}')
    _methods_ = [
        COMMETHOD([], HRESULT, 'get_NumCategories', (['out'], POINTER(c_ulong))),
        COMMETHOD([], HRESULT, 'get_Category', (['in'], c_ulong), (['out'], POINTER(GUID))),
        COMMETHOD([], HRESULT, 'get_NumConnections', (['out'], POINTER(c_ulong))),
        COMMETHOD([], HRESULT, 'get_ConnectionInfo', (['in'], c_ulong), (['in'], c_void_p)),
        COMMETHOD([], HRESULT, 'get_NodeName', (['in'], c_ulong), (['in'], ctypes.c_wchar_p), (['in'], c_ulong),
                  (['out'], POINTER(c_ulong))),
        COMMETHOD([], HRESULT, 'get_NumNodes', (['out'], POINTER(c_ulong))),
        COMMETHOD([], HRESULT, 'get_NodeType', (['in'], c_ulong), (['out'], POINTER(GUID))),
    ]


class IKsControl(IUnknown):
    _iid_ = GUID('{28F54685-06FD-11D2-B27A-00A0C9223196}')
    _methods_ = [COMMETHOD([], HRESULT, 'KsProperty', (['in'], c_void_p), (['in'], c_ulong), (['in'], c_void_p),
                           (['in'], c_ulong), (['in'], POINTER(c_ulong)))]


class IBaseFilter(IUnknown):
    _iid_ = GUID('{56a86895-0ad4-11ce-b03a-0020af0ba770}')


class KSPROPERTY(Structure):
    _fields_ = [('Set', GUID), ('Id', c_ulong), ('Flags', c_ulong)]


class KSP_NODE(Structure):
    _fields_ = [('Property', KSPROPERTY), ('NodeId', c_ulong), ('Reserved', c_ulong)]


class KS_CTRL(Structure):      # KSPROPERTY_CAMERACONTROL_S / KSPROPERTY_VIDEOPROCAMP_S (8-byte aligned)
    _fields_ = [('Property', KSPROPERTY), ('Value', c_long), ('Flags', c_ulong), ('Capabilities', c_ulong),
                ('_pad', c_ulong)]


class KS_CTRL2(Structure):     # KSPROPERTY_CAMERACONTROL_S2 (pan+tilt together)
    _fields_ = [('Property', KSPROPERTY), ('Value1', c_long), ('Flags', c_ulong), ('Capabilities', c_ulong),
                ('Value2', c_long)]


CLSID_SystemDeviceEnum = GUID('{62BE5D10-60EB-11d0-BD3B-00A0C911CE86}')
CLSID_VideoInputDeviceCategory = GUID('{860BB310-5D01-11d0-BD3B-00A0C911CE86}')
CLSID_AudioInputDeviceCategory = GUID('{33D9A762-90C8-11d0-BD43-00A0C911CE86}')
KSNODETYPE_DEV_SPECIFIC = GUID('{941C7AC0-C559-11D0-8A2B-00A0C9255AC1}')
PROPSET_CAMERA = GUID('{C6E13370-30AC-11d0-A18C-00A0C9118956}')
PROPSET_PROCAMP = GUID('{C6E13360-30AC-11d0-A18C-00A0C9118956}')

GET, SET, BASICSUPPORT, TOPOLOGY = 0x1, 0x2, 0x200, 0x10000000
FLAG_AUTO, FLAG_MANUAL = 0x1, 0x2
ERROR_MORE_DATA = 0x800700EA

# KSPROPERTY_VIDCAP_CAMERACONTROL
CAM = {'pan': 0, 'tilt': 1, 'roll': 2, 'zoom': 3, 'exposure': 4, 'iris': 5, 'focus': 6,
       'pantilt': 9, 'pan_rel': 10, 'tilt_rel': 11, 'zoom_rel': 13, 'pantilt_rel': 17}
# KSPROPERTY_VIDCAP_VIDEOPROCAMP
PROC = {'brightness': 0, 'contrast': 1, 'hue': 2, 'saturation': 3, 'sharpness': 4, 'gamma': 5,
        'whitebalance': 7, 'backlight': 8, 'gain': 9, 'powerline': 13}

# Insta360 Link extension units (GUIDs read from the USB descriptor)
XU_MAIN = GUID('{faf1672d-b71b-4793-8c91-7b1c9b7f95f8}')
XU_B = GUID('{e307e649-4618-a3ff-82fc-2d8b5f216773}')
XU_C = GUID('{a8bd5df2-1a98-474e-8dd0-d92672d194fa}')
XU_NO_READ = {('main', 20)}     # tracked people: reading it can make the camera stop answering for seconds
XU_UNITS = {'main': XU_MAIN, 'b': XU_B, 'c': XU_C}


def _hr(e: comtypes.COMError) -> int:
    return e.hresult & 0xFFFFFFFF


@dataclass
class Device:
    name: str
    path: str


def _enum(category: GUID):
    dev_enum = CoCreateInstance(CLSID_SystemDeviceEnum, ICreateDevEnum, CLSCTX_INPROC_SERVER)
    try:
        en = dev_enum.CreateClassEnumerator(byref(category), 0)
    except (comtypes.COMError, ValueError):
        return
    if not en:
        return
    while True:
        try:
            mon, fetched = en.Next(1)
        except comtypes.COMError:
            return
        if not fetched:
            return
        try:
            bag = mon.BindToStorage(None, None, byref(IPropertyBag._iid_)).QueryInterface(IPropertyBag)
        except comtypes.COMError:
            continue                # one broken device must not hide the others
        vals = {}
        for key in ('FriendlyName', 'DevicePath'):
            v = VARIANT()
            try:
                bag.Read(key, ctypes.addressof(v), None)
                vals[key] = v.value
            except comtypes.COMError:
                vals[key] = ''
        yield mon, Device(vals['FriendlyName'] or '', vals['DevicePath'] or '')


def list_video_devices() -> list[Device]:
    return [d for _, d in _enum(CLSID_VideoInputDeviceCategory)]


def list_audio_devices() -> list[Device]:
    return [d for _, d in _enum(CLSID_AudioInputDeviceCategory)]


def find_link() -> Device | None:
    for d in list_video_devices():
        if 'vid_2e1a' in d.path.lower() or 'insta360 link' in d.name.lower():
            return d
    return None


@dataclass
class Range:
    min: int
    max: int
    step: int
    default: int


class KsCamera:
    def __init__(self, device: Device):
        self.device = device
        self.filter = None
        for mon, d in _enum(CLSID_VideoInputDeviceCategory):
            if d.path == device.path:
                self.filter = mon.BindToObject(None, None, byref(IBaseFilter._iid_)).QueryInterface(IBaseFilter)
                break
        if self.filter is None:
            raise OSError('camera not found')
        self.ks = self.filter.QueryInterface(IKsControl)
        self.xu_nodes: dict[str, int] = {}
        try:
            topo = self.filter.QueryInterface(IKsTopologyInfo)
            nodes = [i for i in range(topo.get_NumNodes()) if topo.get_NodeType(i) == KSNODETYPE_DEV_SPECIFIC]
        except comtypes.COMError:
            nodes = []
        for name, guid in XU_UNITS.items():
            for n in nodes:
                if n in self.xu_nodes.values():
                    continue
                if self.xu_len(guid, n, 1) is not None:
                    self.xu_nodes[name] = n
                    break

    def close(self):
        self.ks = None
        self.filter = None

    # -- raw ---------------------------------------------------------------
    def _prop(self, prop, prop_size, data, data_size):
        ret = c_ulong(0)
        self.ks.KsProperty(prop, prop_size, data, data_size, byref(ret))
        return ret.value

    # -- standard controls --------------------------------------------------
    def get(self, pset: GUID, pid: int) -> tuple[int, bool]:
        s = KS_CTRL()
        s.Property.Set, s.Property.Id, s.Property.Flags = pset, pid, GET
        self._prop(byref(s), sizeof(s), byref(s), sizeof(s))
        return s.Value, bool(s.Flags & FLAG_AUTO)

    def set(self, pset: GUID, pid: int, value: int, auto: bool = False):
        s = KS_CTRL()
        s.Property.Set, s.Property.Id, s.Property.Flags = pset, pid, SET
        s.Value, s.Flags = int(value), FLAG_AUTO if auto else FLAG_MANUAL
        self._prop(byref(s), sizeof(s), byref(s), sizeof(s))

    def get2(self, pid: int) -> tuple[int, int]:
        s = KS_CTRL2()
        s.Property.Set, s.Property.Id, s.Property.Flags = PROPSET_CAMERA, pid, GET
        self._prop(byref(s), sizeof(s), byref(s), sizeof(s))
        return s.Value1, s.Value2

    def set2(self, pid: int, v1: int, v2: int):
        s = KS_CTRL2()
        s.Property.Set, s.Property.Id, s.Property.Flags = PROPSET_CAMERA, pid, SET
        s.Value1, s.Value2, s.Flags = int(v1), int(v2), FLAG_MANUAL
        self._prop(byref(s), sizeof(s), byref(s), sizeof(s))

    def range(self, pset: GUID, pid: int) -> Range | None:
        p = KSPROPERTY()
        p.Set, p.Id, p.Flags = pset, pid, BASICSUPPORT
        buf = (ctypes.c_ubyte * 512)()
        try:
            n = self._prop(byref(p), sizeof(p), buf, 512)
        except comtypes.COMError:
            return None
        b = bytes(buf[:n])
        if len(b) < 40:
            return None
        count = struct.unpack_from('<I', b, 32)[0]
        off, rng = 40, None
        default = None
        for _ in range(count):
            if off + 16 > len(b):
                break
            mflags, msize, mcount, flags = struct.unpack_from('<IIII', b, off)
            off += 16
            if mflags in (1, 2) and msize >= 16:     # (stepped) range
                step, _r, mn, mx = struct.unpack_from('<IIii', b, off)
                rng = (mn, mx, step)
            elif mflags == 3 and flags & 1 and msize >= 4:   # default value
                default = struct.unpack_from('<i', b, off)[0]
            off += msize * mcount
        if not rng:
            return None
        if default is None:
            default = min(max(0, rng[0]), rng[1])
        return Range(rng[0], rng[1], max(1, rng[2]), default)

    # -- extension units ----------------------------------------------------
    def _xu_prop(self, guid: GUID, node: int, sel: int, flags: int) -> KSP_NODE:
        p = KSP_NODE()
        p.Property.Set, p.Property.Id, p.Property.Flags, p.NodeId = guid, sel, flags | TOPOLOGY, node
        return p

    def xu_len(self, guid: GUID, node: int, sel: int) -> int | None:
        p = self._xu_prop(guid, node, sel, GET)
        ret = c_ulong(0)
        try:
            self.ks.KsProperty(byref(p), sizeof(p), None, 0, byref(ret))
            return ret.value
        except comtypes.COMError as e:
            if _hr(e) == ERROR_MORE_DATA and ret.value:
                return ret.value
            return None

    def xu_get(self, unit: str, sel: int, length: int | None = None) -> bytes:
        guid, node = XU_UNITS[unit], self.xu_nodes[unit]
        if length is None:
            length = self.xu_len(guid, node, sel)
            if not length:
                raise OSError(f'XU {unit}:{sel} unavailable')
        buf = (ctypes.c_ubyte * length)()
        p = self._xu_prop(guid, node, sel, GET)
        n = self._prop(byref(p), sizeof(p), buf, length)
        return bytes(buf[:n])

    def xu_set(self, unit: str, sel: int, data: bytes):
        guid, node = XU_UNITS[unit], self.xu_nodes[unit]
        buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        p = self._xu_prop(guid, node, sel, SET)
        self._prop(byref(p), sizeof(p), buf, len(data))

    def xu_dump(self) -> dict[str, dict[int, bytes]]:
        out: dict[str, dict[int, bytes]] = {}
        for unit, node in self.xu_nodes.items():
            out[unit] = {}
            for sel in range(1, 33):
                if (unit, sel) in XU_NO_READ:
                    continue
                try:
                    out[unit][sel] = self.xu_get(unit, sel)
                except (OSError, comtypes.COMError):
                    pass
        return out
