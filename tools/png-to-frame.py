import argparse
import struct
import sys
import zlib
from pathlib import Path

SIGNATURE = b"\x89PNG\r\n\x1a\n"
MAX_COLS, MAX_ROWS = 120, 60
CHANNELS = {0: 1, 2: 3, 4: 2, 6: 4}
SHADES = 4


class Unsupported(Exception):
    pass


def chunks(data):
    if not data.startswith(SIGNATURE):
        raise Unsupported("not a PNG file")
    at = len(SIGNATURE)
    while at + 12 <= len(data):
        (length,) = struct.unpack(">I", data[at : at + 4])
        kind, body, end = data[at + 4 : at + 8], data[at + 8 : at + 8 + length], at + 12 + length
        if end > len(data) or zlib.crc32(kind + body) != struct.unpack(">I", data[end - 4 : end])[0]:
            raise Unsupported("the file is truncated or damaged")
        yield kind, body
        if kind == b"IEND":
            return
        at = end
    raise Unsupported("the file is truncated or damaged")


def paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else b if pb <= pc else c


def unfilter(raw, width, height, channels):
    stride, rows, prior = width * channels, [], bytes(width * channels)
    for y in range(height):
        kind, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1 : (y + 1) * (stride + 1)])
        if kind > 4:
            raise Unsupported("the image data is damaged")
        for x in range(stride):
            left = line[x - channels] if x >= channels else 0
            up, corner = prior[x], prior[x - channels] if x >= channels else 0
            line[x] = (line[x] + (0, left, up, (left + up) // 2, paeth(left, up, corner))[kind]) & 0xFF
        rows.append(bytes(line))
        prior = line
    return rows


def decode(data):
    found = list(chunks(data))
    if not found or found[0][0] != b"IHDR" or len(found[0][1]) != 13:
        raise Unsupported("the file has no image header")
    width, height, depth, colour, compression, method, interlace = struct.unpack(">IIBBBBB", found[0][1])
    if depth != 8 or colour not in CHANNELS:
        raise Unsupported("only 8-bit greyscale, RGB and RGBA images are supported; save it without a palette or 16-bit colour")
    if interlace or compression or method:
        raise Unsupported("interlaced images are not supported; save it without interlacing")
    if not 0 < width <= MAX_COLS or not 0 < height <= MAX_ROWS:
        raise Unsupported(f"the image is {width}x{height}; a frame is at most {MAX_COLS}x{MAX_ROWS} pixels")
    channels = CHANNELS[colour]
    expected = height * (width * channels + 1)
    inflate = zlib.decompressobj()
    try:
        raw = inflate.decompress(b"".join(body for kind, body in found if kind == b"IDAT"), expected + 1)
    except zlib.error as err:
        raise Unsupported("the image data is damaged") from err
    if len(raw) != expected:
        raise Unsupported("the image data is damaged")
    return width, channels, unfilter(raw, width, height, channels)


def shade(pixel, threshold):
    grey = pixel[0] if len(pixel) < 3 else round(0.299 * pixel[0] + 0.587 * pixel[1] + 0.114 * pixel[2])
    alpha = pixel[-1] if len(pixel) in (2, 4) else 255
    if alpha < 128 or grey < threshold:
        return "."
    return str(min(SHADES, 1 + (grey - threshold) * SHADES // (256 - threshold)))


def frame(data, threshold):
    width, channels, rows = decode(data)
    lines = ("".join(shade(row[x * channels : (x + 1) * channels], threshold) for x in range(width)) for row in rows)
    return "frame: " + " ".join(f'"{line}"' for line in lines) + ";"


def threshold_value(text):
    value = int(text)
    if not 0 <= value <= 255:
        raise argparse.ArgumentTypeError("must be 0 to 255")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description="Turn PNG images into frame lines of a tiles sprite in a Tarn backdrop, one per image.")
    parser.add_argument("images", nargs="+", type=Path)
    parser.add_argument("--threshold", type=threshold_value, default=32, help="pixels darker than this (0 to 255) stay empty; default 32")
    args = parser.parse_args(argv)
    lines = []
    for image in args.images:
        try:
            lines.append(frame(image.read_bytes(), args.threshold))
        except (Unsupported, OSError) as err:
            print(f"png-to-frame: {image}: {err}", file=sys.stderr)
            return 1
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
