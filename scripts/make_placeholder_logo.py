import struct
import zlib
from pathlib import Path

SIZE = 160


def pixel(x, y):
    corner_x = max(24 - x, 0, x - 135)
    corner_y = max(24 - y, 0, y - 135)
    if corner_x * corner_x + corner_y * corner_y > 24 * 24:
        return (0, 0, 0, 0)
    blue = (29, 78, 216, 255)
    white = (255, 255, 255, 255)
    roof = 33 <= x <= 127 and 39 + abs(x - 80) * 0.54 <= y <= 69
    beam = 35 <= x <= 125 and 72 <= y <= 78
    columns = any(left <= x <= left + 9 for left in (44, 65, 86, 107)) and 82 <= y <= 112
    steps = (38 <= x <= 122 and 116 <= y <= 121) or (32 <= x <= 128 and 125 <= y <= 130)
    return white if roof or beam or columns or steps else blue


def chunk(kind, data):
    return struct.pack('!I', len(data)) + kind + data + struct.pack('!I', zlib.crc32(kind + data) & 0xffffffff)


rows = b''.join(b'\x00' + bytes(channel for x in range(SIZE) for channel in pixel(x, y)) for y in range(SIZE))
png = b'\x89PNG\r\n\x1a\n'
png += chunk(b'IHDR', struct.pack('!2I5B', SIZE, SIZE, 8, 6, 0, 0, 0))
png += chunk(b'IDAT', zlib.compress(rows, 9)) + chunk(b'IEND', b'')
target = Path(__file__).resolve().parents[1] / 'static' / 'img' / 'college-logo.png'
target.parent.mkdir(parents=True, exist_ok=True)
target.write_bytes(png)
