"""Watches the camera's vendor registers and prints every change with a timestamp.

Run it next to the original Insta360 Link Controller, change one setting at a time there,
and read which selector changed and how. Read-only: it never writes to the camera.

    .venv/Scripts/python.exe tools/xu_watch.py [log file]

With a log file, create '<log file>.stop' to end it.
"""
import os
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir, 'src'))
from link_studio import uvc  # noqa: E402

SKIP = {('main', s) for s in (3, 8, 10, 12, 13, 20, 23)}   # identity strings, bulk channels, live face list
NOISY_BYTES = {'main.2': range(32, 52)}                      # live position mirrored in the mode record


def _quiet(key, a, b):
    """Ignore sensor jitter: position wobble, status counter, auto white balance drift."""
    if key == 'main.11' or (a.endswith('auto') and b.endswith('auto')):
        return True
    if key == 'main.26':
        import struct
        ta, pa = struct.unpack('<ii', bytes.fromhex(a))
        tb, pb = struct.unpack('<ii', bytes.fromhex(b))
        return abs(ta - tb) < 1800 and abs(pa - pb) < 1800
    if key in NOISY_BYTES:
        ab, bb = bytes.fromhex(a), bytes.fromhex(b)
        return all(i in NOISY_BYTES[key] for i in range(len(ab)) if ab[i] != bb[i])
    return False


beat = [time.monotonic()]


def main():
    """A camera call can hang when another app grabs the device: poll in a thread, restart on a stall."""
    sys.stdout.reconfigure(encoding='utf-8')
    threading.Thread(target=poll, daemon=True).start()
    last_alive = time.monotonic()
    while True:
        time.sleep(1)
        if _stop_requested():
            os._exit(0)
        if time.monotonic() - beat[0] > 5:
            subprocess.Popen([sys.executable, *sys.argv, '--restarted'])
            os._exit(0)
        if time.monotonic() - last_alive > 60:
            last_alive = time.monotonic()
            _log('alive')


def _stop_requested():
    """Create '<log>.stop' to end the watcher (it may have restarted itself as a new process)."""
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    return bool(args) and os.path.exists(args[0] + '.stop')


def _log(line):
    line = time.strftime('%H:%M:%S ') + line
    try:
        print(line, flush=True)
    except Exception:
        pass
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if args:
        with open(args[0], 'a', encoding='utf-8') as f:
            f.write(line + '\n')


def poll():
    import comtypes
    try:
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
    except OSError:
        pass
    out = _log

    cam = None
    last: dict = {}
    std = {f'cam.{k}': (uvc.PROPSET_CAMERA, v) for k, v in uvc.CAM.items()}
    std.update({f'proc.{k}': (uvc.PROPSET_PROCAMP, v) for k, v in uvc.PROC.items()})
    out('restarted after a stall' if '--restarted' in sys.argv else 'watching, Ctrl+C to stop')
    while True:
        beat[0] = time.monotonic()
        try:
            if cam is None:
                dev = uvc.find_link()
                if not dev:
                    time.sleep(1)
                    continue
                cam = uvc.KsCamera(dev)
                lens = {}
                for unit, node in cam.xu_nodes.items():
                    for sel in range(1, 31):
                        if (unit, sel) in SKIP:
                            continue
                        n = cam.xu_len(uvc.XU_UNITS[unit], node, sel)
                        if n:
                            lens[(unit, sel)] = n
                out(f'camera found, {len(lens)} selectors')
            now = {}
            for (unit, sel), n in lens.items():
                try:
                    now[f'{unit}.{sel}'] = cam.xu_get(unit, sel, n).hex(' ')
                except Exception:
                    pass
            for key, (pset, pid) in std.items():
                try:
                    v, auto = cam.get(pset, pid)
                    now[key] = f'{v}{" auto" if auto else ""}'
                except Exception:
                    pass
            for k, v in now.items():
                if k in last and last[k] != v and _quiet(k, last[k], v):
                    now[k] = last[k]      # keep the old value so slow drifts still show up
                    continue
                if k in last and last[k] != v:
                    a, b = last[k], v
                    if len(v) > 60:
                        ab, bb = bytes.fromhex(a), bytes.fromhex(b)
                        diff = [f'[{i}] {ab[i]:02x}->{bb[i]:02x}' for i in range(min(len(ab), len(bb))) if ab[i] != bb[i]]
                        out(f'{k}: {" ".join(diff[:24])}{" ..." if len(diff) > 24 else ""}')
                    else:
                        out(f'{k}: {a}  ->  {b}')
            last = now
            time.sleep(0.15)
        except Exception as e:
            out(f'camera lost ({e})')
            cam, last = None, {}
            time.sleep(1)


if __name__ == '__main__':
    main()
