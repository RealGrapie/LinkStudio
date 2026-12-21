"""Update check against the GitHub releases of the project, and installing the update.

Two kinds of the built app: installed (Inno Setup, an uninstaller next to the exe) updates by running the new setup
silently; portable (the zip) swaps its own files: the running ones are moved to `_old`, the new ones put in place.
Anything else in the portable folder (recordings, notes) stays where it is.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

REPO = 'RealGrapie/LinkStudio'
API = os.environ.get('LINKSTUDIO_UPDATE_URL') or f'https://api.github.com/repos/{REPO}/releases/latest'
SUFFIX = {'installed': '-setup-x64.exe', 'portable': '-portable-x64.zip'}
KEEP = {'link studio.ini', '_old', '_update'}      # portable: never moved by an update
FILE_LIST = 'files.txt'     # the app's own files, written by tools/build.py


def frozen() -> bool:
    """True in the built app (only that can update itself)."""
    return '__compiled__' in globals()


def exe_path() -> str:
    """The exe's full path (argv[0] may come as a short 8.3 path)."""
    path = os.path.abspath(sys.argv[0])
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(32768)
        if ctypes.windll.kernel32.GetLongPathNameW(path, buf, len(buf)):
            path = buf.value
    except (OSError, AttributeError):
        pass
    return path


def app_dir() -> str:
    return os.path.dirname(exe_path())


def kind() -> str:
    """'installed', 'portable' or '' (running from source)."""
    if not frozen():
        return ''
    return 'installed' if glob.glob(os.path.join(app_dir(), 'unins*.exe')) else 'portable'


def settings_file() -> str | None:
    """The portable app keeps its settings next to the exe."""
    return os.path.join(app_dir(), 'Link Studio.ini') if kind() == 'portable' else None


def parse_version(text: str) -> tuple:
    parts = []
    for p in text.strip().lstrip('vV').split('.'):
        digits = ''.join(c for c in p if c.isdigit())
        if not digits:
            break
        parts.append(int(digits))
    return tuple(parts)


def _open(url, timeout):
    req = urllib.request.Request(url, headers={'User-Agent': 'LinkStudio-updater',
                                               'Accept': 'application/vnd.github+json'})
    return urllib.request.urlopen(req, timeout=timeout)


def check(current: str, what: str) -> dict | None:
    """The newest release if it is newer than `current` and has a file for this kind of app."""
    with _open(API, 15) as r:
        rel = json.load(r)
    if rel.get('draft') or rel.get('prerelease'):
        return None
    version = (rel.get('tag_name') or '').lstrip('vV')
    if not version or parse_version(version) <= parse_version(current):
        return None
    for a in rel.get('assets') or []:
        if a.get('name', '').endswith(SUFFIX[what]):
            digest = a.get('digest') or ''
            return {'version': version, 'kind': what, 'name': a['name'], 'url': a['browser_download_url'],
                    'notes': (rel.get('body') or '').strip(),
                    'size': int(a.get('size') or 0),
                    'sha256': digest[7:].lower() if digest.startswith('sha256:') else '',
                    'page': rel.get('html_url') or f'https://github.com/{REPO}/releases/latest'}
    return None


def download(info: dict, dest: str, progress=None) -> None:
    """Downloads to `dest`; raises on a network error, a wrong size or checksum."""
    h = hashlib.sha256()
    done = 0
    try:
        with _open(info['url'], 30) as r, open(dest, 'wb') as f:
            total = info['size'] or int(r.headers.get('Content-Length') or 0)
            while chunk := r.read(256 * 1024):
                f.write(chunk)
                h.update(chunk)
                done += len(chunk)
                if progress and total:
                    progress(min(done / total, 1.0))
        if info['size'] and done != info['size']:
            raise RuntimeError(f'size {done} != {info["size"]}')
        if info['sha256'] and h.hexdigest() != info['sha256']:
            raise RuntimeError('checksum mismatch')
    except BaseException:
        try:
            os.remove(dest)
        except OSError:
            pass
        raise


def download_path(info: dict) -> str:
    if info['kind'] == 'installed':
        return os.path.join(tempfile.gettempdir(), info['name'])
    return os.path.join(app_dir(), '_update.zip')


def _spawn(cmd: list[str]) -> None:
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        subprocess.Popen(cmd, creationflags=flags | 0x01000000, close_fds=True)    # CREATE_BREAKAWAY_FROM_JOB
    except OSError:
        subprocess.Popen(cmd, creationflags=flags, close_fds=True)


def _files(root: str, skip=()) -> list[str]:
    """Relative paths of all files under root, skipping top-level names in `skip`."""
    out = []
    for dirpath, dirs, files in os.walk(root):
        rel = os.path.relpath(dirpath, root)
        if rel == '.':
            dirs[:] = [d for d in dirs if d.lower() not in skip]
            files = [f for f in files if f.lower() not in skip]
        out += [os.path.normpath(os.path.join(rel, f)) for f in files]
    return out


def _own_files(app: str, new: list[str]) -> list[str]:
    """The app's files that are there now: those on its list, and any the new version brings too."""
    names = {os.path.normcase(f): f for f in new}
    try:
        with open(os.path.join(app, FILE_LIST), encoding='utf-8') as f:
            for line in f.read().splitlines():
                rel = os.path.normpath(line.strip()) if line.strip() else ''
                if rel and not os.path.isabs(rel) and not os.path.splitdrive(rel)[0] and not rel.startswith('..'):
                    names.setdefault(os.path.normcase(rel), rel)
    except (OSError, UnicodeDecodeError):
        pass
    return [f for f in names.values()
            if f.split(os.sep)[0].lower() not in KEEP and os.path.isfile(os.path.join(app, f))]


def _move(src: str, dst: str) -> None:
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    os.replace(src, dst)


def swap_portable(zip_path: str, app: str) -> None:
    """Puts the files of the new zip in place of the running app's (running files can be renamed, not overwritten).
    Only the app's own files are touched. Everything moved is put back if a step fails."""
    new_root = os.path.join(app, '_update')
    old_root = os.path.join(app, '_old')
    shutil.rmtree(new_root, ignore_errors=True)
    shutil.rmtree(old_root, ignore_errors=True)
    try:
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(new_root)
        os.remove(zip_path)
        tops = os.listdir(new_root)
        src = os.path.join(new_root, tops[0]) if len(tops) == 1 and os.path.isdir(os.path.join(new_root, tops[0])) \
            else new_root
        if not os.path.isfile(os.path.join(src, 'Link Studio.exe')):
            raise RuntimeError('no Link Studio.exe in the update')
        new_files = _files(src, KEEP)
    except Exception:
        shutil.rmtree(new_root, ignore_errors=True)
        raise
    moved_old, moved_new = [], []
    try:
        for rel in _own_files(app, new_files):
            _move(os.path.join(app, rel), os.path.join(old_root, rel))
            moved_old.append(rel)
        for rel in new_files:
            _move(os.path.join(src, rel), os.path.join(app, rel))
            moved_new.append(rel)
    except OSError:
        for rel in moved_new:
            try:
                _move(os.path.join(app, rel), os.path.join(src, rel))
            except OSError:
                pass
        for rel in moved_old:
            try:
                _move(os.path.join(old_root, rel), os.path.join(app, rel))
            except OSError:
                pass
        shutil.rmtree(new_root, ignore_errors=True)
        if not _files(old_root):            # everything is back: drop the empty folders
            shutil.rmtree(old_root, ignore_errors=True)
        raise
    shutil.rmtree(new_root, ignore_errors=True)


def install(info: dict, file: str, relaunch_args: list[str]) -> None:
    """Starts installing a downloaded update; the caller quits right after."""
    if info['kind'] == 'installed':
        args = ' '.join(relaunch_args)
        _spawn([file, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/CLOSEAPPLICATIONS',
                f'/relaunch={args}'])
    else:
        swap_portable(file, app_dir())
        _spawn([exe_path(), *relaunch_args])


def clean_after_update() -> bool:
    """Removes what the previous version left; False while it is still in use (try again later)."""
    ok = True
    old = os.path.join(app_dir(), '_old')
    if os.path.isdir(old):
        shutil.rmtree(old, ignore_errors=True)
        ok = not os.path.exists(old)
    shutil.rmtree(os.path.join(app_dir(), '_update'), ignore_errors=True)
    for f in glob.glob(os.path.join(tempfile.gettempdir(), 'LinkStudio-*' + SUFFIX['installed'])):
        try:
            os.remove(f)
        except OSError:
            ok = False          # the setup is still finishing
    return ok
