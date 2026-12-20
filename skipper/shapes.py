"""Antialiased shapes for the canvas.

Tk on Windows draws canvas shapes (polygons, ovals, slanted lines) without antialiasing, so their
edges look jagged, which shows most on scaled displays. Instead, shapes are rendered here as RGBA
PNG images: each pixel's coverage comes from its distance to the shape's edge, and transparent
pixels let whatever is behind show through. Pure Python, no extra packages.
"""

import math
import struct
import zlib


def _rgb(color):
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def _coverage(distance):
    """How much of a pixel lies inside an edge, from the signed distance of its center (negative inside)."""
    return min(1.0, max(0.0, 0.5 - distance))


def _pixel(rgb, alpha):
    return bytes((*rgb, round(alpha * 255)))


def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def png(width, height, rows):
    """An RGBA PNG from rows of width * 4 bytes."""
    raw = b"".join(b"\x00" + row for row in rows)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 1))
            + chunk(b"IEND", b""))


def _rounded_rect_distance(x, y, width, height, radius):
    """Signed distance from (x, y) to a rounded rectangle filling [0, width] x [0, height]."""
    qx = abs(x - width / 2) - (width / 2 - radius)
    qy = abs(y - height / 2) - (height / 2 - radius)
    return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - radius


def rounded_rect(width, height, radius, fill, outline=None, line=1.0):
    """PNG of a filled rounded rectangle with an optional outline `line` pixels wide.

    A radius of half the side makes a circle. Only the pixels near the left and right edges are
    computed per row; the rest of each row repeats one pixel, so big cards stay cheap.
    """
    radius = max(0.0, min(radius, width / 2, height / 2))
    fill_rgb, outline_rgb = _rgb(fill), _rgb(outline or fill)

    def pixel(x, y):
        d = _rounded_rect_distance(x + 0.5, y + 0.5, width, height, radius)
        alpha = _coverage(d)
        if alpha == 0.0:
            return _pixel(fill_rgb, 0.0)
        inner = _coverage(d + line)  # 1 inside the outline band's inner edge
        return _pixel(_mix(outline_rgb, fill_rgb, inner), alpha)

    edge = min(width // 2, math.ceil(radius + line) + 2)  # columns that can differ from the row's middle
    half_rows = []
    for y in range((height + 1) // 2):
        left = b"".join(pixel(x, y) for x in range(edge))
        middle_width = width - 2 * edge
        middle = pixel(width // 2, y) * middle_width if middle_width > 0 else b""
        right = b"".join(left[i:i + 4] for i in range(len(left) - 4, -1, -4))  # mirrored
        half_rows.append(left + middle + right)
    rows = half_rows + half_rows[:height // 2][::-1]
    return png(width, height, rows)


def _segment_distance(x, y, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
    return math.hypot(x - (x1 + t * dx), y - (y1 + t * dy))


def round_button(size, fill, outline, glyph_color, glyph, line=1.0, glyph_width=1.6, arm=4.2):
    """PNG of a round button with a "minimize" (dash) or "close" (cross) glyph, `size` pixels across."""
    fill_rgb, outline_rgb, glyph_rgb = _rgb(fill), _rgb(outline), _rgb(glyph_color)
    c = size / 2
    if glyph == "close":
        segments = [(c - arm, c - arm, c + arm, c + arm), (c - arm, c + arm, c + arm, c - arm)]
    else:
        segments = [(c - arm - glyph_width / 2, c, c + arm + glyph_width / 2, c)]
    rows = []
    for y in range(size):
        row = []
        for x in range(size):
            px, py = x + 0.5, y + 0.5
            d = math.hypot(px - c, py - c) - c
            alpha = _coverage(d)
            color = _mix(outline_rgb, fill_rgb, _coverage(d + line))
            stroke = min(_segment_distance(px, py, *segment) for segment in segments) - glyph_width / 2
            color = _mix(color, glyph_rgb, _coverage(stroke))
            row.append(_pixel(color, alpha))
        rows.append(b"".join(row))
    return png(size, size, rows)
