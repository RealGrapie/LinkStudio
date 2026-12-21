"""System-wide hotkeys (RegisterHotKey) delivered through Qt's native event filter."""
from __future__ import annotations

import ctypes
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal

user32 = ctypes.WinDLL('user32', use_last_error=True)
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]

WM_HOTKEY = 0x0312
WM_ERASEBKGND = 0x0014
user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.FillRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.RECT), ctypes.c_void_p]
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000

_VK = {
    'Left': 0x25, 'Up': 0x26, 'Right': 0x27, 'Down': 0x28, 'Space': 0x20, 'Tab': 0x09,
    'Return': 0x0D, 'Enter': 0x0D, 'Esc': 0x1B, 'Escape': 0x1B, 'Backspace': 0x08,
    'Ins': 0x2D, 'Insert': 0x2D, 'Del': 0x2E, 'Delete': 0x2E, 'Home': 0x24, 'End': 0x23,
    'PgUp': 0x21, 'PgDown': 0x22, '+': 0xBB, '=': 0xBB, '-': 0xBD, ',': 0xBC, '.': 0xBE,
    '/': 0xBF, ';': 0xBA, "'": 0xDE, '[': 0xDB, ']': 0xDD, '\\': 0xDC, '`': 0xC0,
    'Print': 0x2C, 'Pause': 0x13,
}


def parse(seq: str) -> tuple[int, int] | None:
    """'Ctrl+Alt+Up' -> (modifiers, virtual key)."""
    if not seq:
        return None
    parts = seq.replace('++', '+Plus').split('+')
    mods, key = 0, None
    for p in parts:
        p = '+' if p == 'Plus' else p
        low = p.lower()
        if low in ('ctrl', 'control'):
            mods |= MOD_CONTROL
        elif low == 'alt':
            mods |= MOD_ALT
        elif low == 'shift':
            mods |= MOD_SHIFT
        elif low in ('meta', 'win'):
            mods |= MOD_WIN
        else:
            key = p
    if key is None:
        return None
    if len(key) == 1 and key.upper().isalnum():
        vk = ord(key.upper())
    elif key.upper().startswith('F') and key[1:].isdigit():
        vk = 0x6F + int(key[1:])
    else:
        vk = _VK.get(key)
    if vk is None:
        return None
    return mods, vk


def key_name(scan_code: int) -> str:
    """The name parse() knows for a letter, digit or punctuation key, '' for any other key. Independent of the
    input language: a hotkey is a virtual key, and those keep their Latin letters in every layout."""
    vk = user32.MapVirtualKeyW(scan_code & 0xFF, 1)        # MAPVK_VSC_TO_VK
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        return chr(vk)
    return next((k for k, v in _VK.items() if v == vk and k in "=-,./;'[]\\`"), '')


class _Filter(QAbstractNativeEventFilter):
    def __init__(self, owner: 'Hotkeys'):
        super().__init__()
        self.owner = owner

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) in (b'windows_generic_MSG', b'windows_dispatcher_MSG'):
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY:
                self.owner._fire(msg.wParam)
                return True, 0
            if msg.message == WM_ERASEBKGND:
                # a fast resize outruns the renderer: fill the new strip with the window colour, not white
                brush = self.owner.erase_brushes.get(int(msg.hWnd or 0))
                if brush and msg.wParam:
                    rc = wintypes.RECT()
                    user32.GetClientRect(msg.hWnd, ctypes.byref(rc))
                    user32.FillRect(ctypes.c_void_p(msg.wParam), ctypes.byref(rc), ctypes.c_void_p(brush))
                    return True, 1
        return False, 0


class Hotkeys(QObject):
    triggered = Signal(str)

    def __init__(self, app):
        super().__init__()
        self._filter = _Filter(self)
        app.installNativeEventFilter(self._filter)
        self._ids: dict[int, str] = {}
        self.erase_brushes: dict[int, int] = {}     # hwnd -> GDI brush for WM_ERASEBKGND
        self._next = 1
        self.failed: list[str] = []

    def _fire(self, hid):
        action = self._ids.get(int(hid))
        if action:
            self.triggered.emit(action)

    def clear(self):
        for hid in list(self._ids):
            user32.UnregisterHotKey(None, hid)
        self._ids.clear()

    def apply(self, mapping: dict[str, str]) -> list[str]:
        """Registers {action: 'Ctrl+Alt+X'}; returns actions whose keys are taken."""
        self.clear()
        self.failed = []
        for action, seq in mapping.items():
            parsed = parse(seq)
            if not parsed:
                continue
            mods, vk = parsed
            hid = self._next
            self._next += 1
            repeat = action.startswith(('gimbal', 'zoom')) and action != 'gimbalReset'
            if user32.RegisterHotKey(None, hid, mods | (0 if repeat else MOD_NOREPEAT), vk):
                self._ids[hid] = action
            else:
                self.failed.append(action)
        return self.failed
