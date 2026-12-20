"""The app icon: a gold four-pointed sparkle on night blue.

The same drawing feeds the window icon (through Tk) and the .exe icon (an .ico file).
"""

import struct
import zlib

ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)


def _rgb(color):
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def pixels(size, background, foreground, samples=3):
    """Rows of #rrggbb colors, antialiased by supersampling."""
    bg, fg = _rgb(background), _rgb(foreground)
    half = size / 2
    rows = []
    for py in range(size):
        row = []
        for px in range(size):
            covered = 0
            for sy in range(samples):
                for sx in range(samples):
                    x = (px + (sx + 0.5) / samples - half) / (half * 0.84)
                    y = (py + (sy + 0.5) / samples - half) / (half * 0.84)
                    covered += abs(x) ** 0.55 + abs(y) ** 0.55 <= 1
            t = covered / samples ** 2
            row.append("#" + "".join(f"{round(a + (b - a) * t):02x}" for a, b in zip(bg, fg)))
        rows.append(row)
    return rows


def png_bytes(rows):
    """An opaque RGBA PNG of the given rows of #rrggbb colors."""
    height, width = len(rows), len(rows[0])
    raw = b"".join(b"\x00" + b"".join(bytes(_rgb(color)) + b"\xff" for color in row) for row in rows)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b""))


def ico_bytes(background, foreground, sizes=ICO_SIZES):
    """A Windows .ico holding one PNG image per size."""
    images = [png_bytes(pixels(size, background, foreground)) for size in sizes]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = len(header) + 16 * len(images)
    entries = b""
    for size, image in zip(sizes, images):
        side = size if size < 256 else 0  # 0 means 256 in an .ico
        entries += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(image), offset)
        offset += len(image)
    return header + entries + b"".join(images)
