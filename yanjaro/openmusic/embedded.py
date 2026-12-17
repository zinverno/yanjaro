"""Read a bounded front cover on the local image thread. Never resolve a linked picture."""

import os

from PySide6.QtCore import QBuffer, QIODevice, QSize, Qt
from PySide6.QtGui import QImageReader

LIMIT = 4 * 1024**2


def synchsafe(b):
    if max(b) >= 128:
        return 0
    return (b[0] << 21) | (b[1] << 14) | (b[2] << 7) | b[3]


def apic(frame):
    if len(frame) < 6:
        return
    split = frame.find(b"\0", 1, 81)
    if split < 1 or split + 2 >= len(frame) or frame[1:split] == b"-->" or frame[split + 1] not in (0, 3):
        return
    text = frame[split + 2 :]
    if frame[0] in (1, 2):
        end = next((i for i in range(0, min(len(text) - 1, 4096), 2) if text[i : i + 2] == b"\0\0"), -1)
        if end >= 0:
            return text[end + 2 :]
    elif frame[0] in (0, 3) and b"\0" in text:
        return text.partition(b"\0")[2]


def picture(f):
    head = f.read(10)
    if len(head) != 10:
        return
    if head.startswith(b"fLaC"):
        f.seek(4)
        for _ in range(128):
            h = f.read(4)
            if len(h) != 4:
                return
            size = int.from_bytes(h[1:], "big")
            if size + f.tell() > LIMIT:
                return
            if h[0] & 127 == 6:
                block = f.read(size)
                if int.from_bytes(block[:4], "big") in (0, 3):
                    off = 8 + int.from_bytes(block[4:8], "big")
                    off += 20 + int.from_bytes(block[off : off + 4], "big")
                    if (
                        off + 4 <= len(block)
                        and int.from_bytes(block[off : off + 4], "big") == len(block) - off - 4
                    ):
                        return block[off + 4 :]
            else:
                f.seek(size, 1)
            if h[0] & 128:
                return
        return
    # ID3v2.3/4. Unsupported extended, compressed or unsynchronised tags use the print.
    if head[:3] != b"ID3" or head[3] not in (3, 4) or head[5] & 0xC0:
        return
    end = 10 + min(LIMIT, synchsafe(head[6:]))
    for _ in range(256):
        h = f.read(10)
        if len(h) != 10 or not h[0]:
            return
        n = synchsafe(h[4:8]) if head[3] == 4 else int.from_bytes(h[4:8], "big")
        if not n or f.tell() + n > end:
            return
        if h[:4] == b"APIC" and not h[9]:
            data = apic(f.read(n))
            if data:
                return data
        else:
            f.seek(n, 1)


def cover(path, stamp, side):
    try:
        # Files must still correspond to the catalogue entry, including after a rescan.
        with open(path, "rb", opener=lambda p, flags: os.open(p, flags | os.O_NOFOLLOW | os.O_NONBLOCK)) as f:
            s = os.fstat(f.fileno())
            if (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns) != stamp:
                return
            data = picture(f)
    except OSError:
        return
    if not data or not data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
        return
    buf = QBuffer()
    buf.setData(data)
    buf.open(QIODevice.ReadOnly)
    reader = QImageReader(buf, b"jpeg" if data.startswith(b"\xff") else b"png")
    reader.setAutoDetectImageFormat(False)
    dim = reader.size()
    if dim.isEmpty() or max(dim.width(), dim.height()) > 6000 or dim.width() * dim.height() > 16000000:
        return
    reader.setScaledSize(dim.scaled(QSize(side, side), Qt.KeepAspectRatio))
    reader.setAutoTransform(True)
    image = reader.read()
    return image if not image.isNull() else None
