import os
import struct
import sys
import zlib


def _get_app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


ASSETS_DIR = os.path.join(_get_app_dir(), "assets")
ICON_PATH = os.path.join(ASSETS_DIR, "cornerpad.ico")


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def _encode_rgba_png(width: int, height: int, rows: bytes) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(rows, level=6)
    return b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")


def _render_icon_png(size: int) -> bytes:
    """unprompted.cool palette trackpad icon: #121816 slate-forest + #C47A4A + #6EC48C + #6FC3D8."""
    rows = bytearray()
    pad = max(1, size // 12)
    border = max(1, size // 16)
    bar_w = max(2, int(size * 0.16))
    bar_h = max(2, int(size * 0.19))

    bg_dark = (18, 24, 22, 255)      # #121816
    outline = (62, 66, 58, 255)      # muted cream hairline
    terracotta = (196, 122, 74, 255)  # #C47A4A (Left - Brightness)
    sage = (110, 196, 140, 255)      # #6EC48C (Right - Volume)
    cyan = (111, 195, 216, 255)      # #6FC3D8 (Bottom - Seek)
    center = (28, 36, 33, 255)
    trans = (0, 0, 0, 0)

    r_outer = max(2.0, size * 0.20)
    top_y = pad
    bot_y = size - pad - 1
    left_x = pad
    right_x = size - pad - 1

    def inside_rounded_rect(px: int, py: int) -> bool:
        if px < left_x or px > right_x or py < top_y or py > bot_y:
            return False
        cx = min(max(px, left_x + r_outer), right_x - r_outer)
        cy = min(max(py, top_y + r_outer), bot_y - r_outer)
        return (px - cx) ** 2 + (py - cy) ** 2 <= r_outer ** 2

    for y in range(size):
        rows.append(0)
        for x in range(size):
            if not inside_rounded_rect(x, y):
                rows.extend(trans)
                continue
            on_edge = (
                x < left_x + border
                or x > right_x - border
                or y < top_y + border
                or y > bot_y - border
            )
            if on_edge:
                rows.extend(outline)
            elif y >= bot_y - border - bar_h:
                rows.extend(cyan)
            elif x <= left_x + border + bar_w:
                rows.extend(terracotta)
            elif x >= right_x - border - bar_w:
                rows.extend(sage)
            elif (size * 0.42 <= x <= size * 0.58) and (size * 0.36 <= y <= size * 0.52):
                rows.extend(center)
            else:
                rows.extend(bg_dark)

    return _encode_rgba_png(size, size, bytes(rows))


def ensure_icon_file(path: str = ICON_PATH) -> str:
    """Returns cornerpad.ico if it already exists; otherwise generates a fallback icon."""
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    sizes = [16, 32, 48, 64]
    images = [(s, _render_icon_png(s)) for s in sizes]

    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries = bytearray()
    payload = bytearray()
    for s, png in images:
        entries.extend(struct.pack("<BBBBHHII", s, s, 0, 0, 1, 32, len(png), offset))
        payload.extend(png)
        offset += len(png)

    with open(path, "wb") as f:
        f.write(header + bytes(entries) + bytes(payload))
    return path
