"""Generate the Wisdom AI icon using only the Python standard library."""
import math
import struct
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
MASTER = 512
SCALE = MASTER / 100


def curve(a, b, c, d, steps=48):
    return [tuple((1-t)**3*a[i] + 3*(1-t)**2*t*b[i] +
                  3*(1-t)*t*t*c[i] + t**3*d[i] for i in (0, 1))
            for t in (n / steps for n in range(steps + 1))]


def ribbon(offset):
    top = curve((20, 45+offset), (42, 44+offset), (52, 19+offset), (80, 24+offset))
    bottom = curve((80, 34+offset), (53, 29+offset), (43, 55+offset), (20, 55+offset))
    return top + bottom


def fill_polygon(pixels, points, color):
    points = [(x*SCALE, y*SCALE) for x, y in points]
    for y in range(MASTER):
        scan = y + 0.5
        crossings = []
        for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
            if min(y1, y2) <= scan < max(y1, y2):
                crossings.append(x1 + (scan-y1)*(x2-x1)/(y2-y1))
        crossings.sort()
        for left, right in zip(crossings[::2], crossings[1::2]):
            start = max(0, math.ceil(left-0.5))
            end = min(MASTER, math.ceil(right-0.5))
            for x in range(start, end):
                pixels[y*MASTER+x] = (*color, 255)


def artwork():
    pixels = []
    for y in range(MASTER):
        for x in range(MASTER):
            u, v = (x+0.5)/SCALE, (y+0.5)/SCALE
            dx, dy = max(23-u, 0, u-77), max(23-v, 0, v-77)
            distance = math.hypot(dx, dy)
            if distance > 20:
                pixels.append((0, 0, 0, 0))
            else:
                shade = (u+v)/200
                color = (int(31-12*shade), int(76-25*shade), int(70-21*shade))
                if distance > 18.8:
                    color = (72, 119, 105)
                pixels.append((*color, 255))
    fill_polygon(pixels, ribbon(0), (213, 236, 210))
    fill_polygon(pixels, ribbon(17), (112, 187, 164))
    # A small offset accent balances the two flowing bands.
    for y in range(int(70*SCALE), int(79*SCALE)):
        for x in range(int(69*SCALE), int(78*SCALE)):
            if math.hypot((x+0.5)/SCALE-73.5, (y+0.5)/SCALE-74.5) <= 3:
                pixels[y*MASTER+x] = (235, 195, 119, 255)
    return pixels


def resize(pixels, size):
    result = bytearray()
    for y in range(size):
        y0, y1 = y*MASTER//size, (y+1)*MASTER//size
        for x in range(size):
            x0, x1 = x*MASTER//size, (x+1)*MASTER//size
            samples = [pixels[sy*MASTER+sx] for sy in range(y0, y1) for sx in range(x0, x1)]
            alpha = sum(p[3] for p in samples)
            if alpha:
                result.extend(round(sum(p[c]*p[3] for p in samples)/alpha) for c in range(3))
                result.append(round(alpha/len(samples)))
            else:
                result.extend((0, 0, 0, 0))
    return result


def png(size, rgba):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag+data) & 0xffffffff)
    rows = b"".join(b"\0" + rgba[y*size*4:(y+1)*size*4] for y in range(size))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def main():
    pixels = artwork()
    sizes = (16, 24, 32, 48, 64, 128, 256)
    images = [png(size, resize(pixels, size)) for size in sizes]
    offset = 6 + 16*len(sizes)
    entries = bytearray()
    for size, image in zip(sizes, images):
        entries.extend(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(image), offset))
        offset += len(image)
    icon = struct.pack("<HHH", 0, 1, len(sizes)) + entries + b"".join(images)
    (HERE / "wisdom-dialogue-v2.ico").write_bytes(icon)
    (HERE / "wisdom.ico").write_bytes(icon)
    (HERE / "wisdom-preview.png").write_bytes(images[-1])
    header_assets = HERE.parent / "frontend" / "public"
    header_assets.mkdir(parents=True, exist_ok=True)
    (header_assets / "wisdom-mark.png").write_bytes(images[-1])


if __name__ == "__main__":
    main()
