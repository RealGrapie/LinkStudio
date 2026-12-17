"""Writes assets/link_studio.ico from the icon drawn in code (PNG-compressed ICO entries)."""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir, 'src'))
from PySide6.QtCore import QBuffer, QByteArray, QIODevice  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

from link_studio import app_icon  # noqa: E402

app = QGuiApplication(sys.argv)
icon = app_icon()
sizes = [16, 24, 32, 48, 64, 128, 256]
blobs = []
for s in sizes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    icon.pixmap(s, s).toImage().save(buf, 'PNG')
    blobs.append(bytes(ba))
out = struct.pack('<HHH', 0, 1, len(sizes))
offset = 6 + 16 * len(sizes)
for s, b in zip(sizes, blobs):
    out += struct.pack('<BBBBHHII', s % 256, s % 256, 0, 0, 1, 32, len(b), offset)
    offset += len(b)
out += b''.join(blobs)
path = os.path.join(os.path.dirname(__file__), os.pardir, 'assets', 'link_studio.ico')
open(path, 'wb').write(out)
print('written', os.path.abspath(path), len(out))
