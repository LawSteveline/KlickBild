"""Package the same Qt artwork as a multi-resolution Windows icon."""
import struct
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtWidgets import QApplication
from klickbild import ICON_SIZES, scissors_pixmap

app = QApplication([])
dest = Path(__file__).parent / "build" / "KlickBild.ico"
dest.parent.mkdir(exist_ok=True)
header = bytearray(struct.pack("<HHH", 0, 1, len(ICON_SIZES)))
images = bytearray()
offset = 6 + 16 * len(ICON_SIZES)
for size in ICON_SIZES:
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    if not scissors_pixmap(size).save(buf, "PNG"):
        raise RuntimeError("Symbol konnte nicht erzeugt werden")
    data = bytes(buf.data())
    header.extend(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0,
                              1, 32, len(data), offset + len(images)))
    images.extend(data)
dest.write_bytes(header + images)
