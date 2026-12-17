"""Status screens for an MMI 3G Basic (issue #59).

showScreen draws an 800x480 PNG, but a 3G Basic's screen shows only its
top-left 400x240. Each picture in core/lib/ is reduced to half size (every
2x2 block of pixels averaged, the exact area filter for 2:1) and placed
top-left on an 800x480 canvas of the picture's own background colour (its
bottom-right pixel), in the original's format. The results go to
core/lib/basic/.

    python builder/make_basic_screens.py           # write core/lib/basic/*.png
    python builder/make_basic_screens.py --check   # exit 1 if any is stale

Plain Python (zlib only), for 8-bit RGB or RGBA PNGs without interlacing.
"""
import os
import struct
import sys
import zlib

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(REPO_ROOT, 'core', 'lib')
BASIC = os.path.join(LIB, 'basic')
SCREENS = ('running', 'done', 'failed', 'gem_enabled', 'gem_disabled')
SIGNATURE = b'\x89PNG\r\n\x1a\n'
CHANNELS = {2: 3, 6: 4}         # PNG colour type: RGB, RGBA


def read_png(path):
    """(width, height, colour type, rows of bytes) of an 8-bit RGB/RGBA PNG."""
    with open(path, 'rb') as f:
        data = f.read()
    if data[:8] != SIGNATURE:
        raise ValueError(f'{path}: not a PNG')
    pos, idat, header = 8, [], None
    while pos < len(data):
        length, kind = struct.unpack('>I4s', data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        if kind == b'IHDR':
            header = struct.unpack('>IIBBBBB', body)
        elif kind == b'IDAT':
            idat.append(body)
        pos += 12 + length
    width, height, depth, colour, _, _, interlace = header
    if depth != 8 or colour not in CHANNELS or interlace:
        raise ValueError(f'{path}: only 8-bit RGB/RGBA without interlacing')
    bpp = CHANNELS[colour]
    stride = width * bpp
    raw = zlib.decompress(b''.join(idat))
    rows, prev, i = [], bytearray(stride), 0
    for _ in range(height):
        kind = raw[i]
        row = bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        if kind == 1:
            for x in range(bpp, stride):
                row[x] = (row[x] + row[x - bpp]) & 255
        elif kind == 2:
            row = bytearray((a + b) & 255 for a, b in zip(row, prev))
        elif kind == 3:
            for x in range(stride):
                left = row[x - bpp] if x >= bpp else 0
                row[x] = (row[x] + ((left + prev[x]) >> 1)) & 255
        elif kind == 4:
            for x in range(stride):
                a = row[x - bpp] if x >= bpp else 0
                b = prev[x]
                c = prev[x - bpp] if x >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                row[x] = (row[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        elif kind != 0:
            raise ValueError(f'{path}: unknown row filter {kind}')
        rows.append(bytes(row))
        prev = row
    return width, height, colour, rows


def write_png(path, width, height, colour, rows):
    """An 8-bit RGB/RGBA PNG; each row takes the cheapest of filters 0, 1, 2."""
    bpp = CHANNELS[colour]
    out, prev = bytearray(), bytes(len(rows[0]))
    for row in rows:
        sub = bytes((row[x] - (row[x - bpp] if x >= bpp else 0)) & 255 for x in range(len(row)))
        up = bytes((a - b) & 255 for a, b in zip(row, prev))
        best = min(((0, row), (1, sub), (2, up)),
                   key=lambda c: sum(v if v < 128 else 256 - v for v in c[1]))
        out.append(best[0])
        out += best[1]
        prev = row

    def chunk(kind, body):
        return (struct.pack('>I', len(body)) + kind + body
                + struct.pack('>I', zlib.crc32(kind + body) & 0xFFFFFFFF))

    header = struct.pack('>IIBBBBB', width, height, 8, colour, 0, 0, 0)
    with open(path, 'wb') as f:
        f.write(SIGNATURE + chunk(b'IHDR', header)
                + chunk(b'IDAT', zlib.compress(bytes(out), 9)) + chunk(b'IEND', b''))


def basic_rows(width, height, colour, rows):
    """The picture at half size, top-left on a canvas of its background colour."""
    bpp = CHANNELS[colour]
    background = rows[-1][-bpp:]
    half_w, half_h = width // 2, height // 2
    out = []
    for y in range(half_h):
        top, bottom = rows[2 * y], rows[2 * y + 1]
        row = bytearray()
        for x in range(half_w):
            i = 2 * x * bpp
            for ch in range(bpp):
                total = (top[i + ch] + top[i + bpp + ch]
                         + bottom[i + ch] + bottom[i + bpp + ch])
                row.append((total + 2) // 4)
        out.append(bytes(row) + background * (width - half_w))
    blank = background * width
    out.extend(blank for _ in range(height - half_h))
    return out


def expected(name):
    width, height, colour, rows = read_png(os.path.join(LIB, f'{name}.png'))
    return width, height, colour, basic_rows(width, height, colour, rows)


def main(argv):
    check = '--check' in argv
    stale = []
    os.makedirs(BASIC, exist_ok=True)
    for name in SCREENS:
        width, height, colour, rows = expected(name)
        target = os.path.join(BASIC, f'{name}.png')
        if check:
            if not os.path.isfile(target) or read_png(target) != (width, height, colour, rows):
                stale.append(target)
            continue
        write_png(target, width, height, colour, rows)
        print(f'  [OK] {os.path.relpath(target, REPO_ROOT)}')
    if stale:
        print('stale (run builder/make_basic_screens.py):', *stale, sep='\n  ')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
