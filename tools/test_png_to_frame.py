import contextlib
import importlib.util
import io
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

TOOL = Path(__file__).resolve().parent / "png-to-frame.py"
SPEC = importlib.util.spec_from_file_location("png_to_frame", TOOL)
converter = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(converter)
sys.path.insert(0, str(TOOL.parent.parent / "site"))
import store  # noqa: E402


def chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def filtered(row, kind, prior, channels):
    out = bytearray()
    for x, value in enumerate(row):
        left = row[x - channels] if x >= channels else 0
        up, corner = prior[x], prior[x - channels] if x >= channels else 0
        out.append((value - (0, left, up, (left + up) // 2, converter.paeth(left, up, corner))[kind]) & 0xFF)
    return bytes([kind]) + bytes(out)


def png(rows, colour=2, depth=8, interlace=0, filters=(0,)):
    channels = converter.CHANNELS.get(colour, 1)
    width = len(rows[0]) // channels
    prior, raw = bytes(len(rows[0])), b""
    for y, row in enumerate(rows):
        raw += filtered(bytes(row), filters[y % len(filters)], prior, channels)
        prior = bytes(row)
    header = struct.pack(">IIBBBBB", width, len(rows), depth, colour, 0, 0, interlace)
    return converter.SIGNATURE + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


BLACK, WHITE, GREY = (0, 0, 0), (255, 255, 255), (120, 120, 120)


def rgb(*pixels):
    return [c for p in pixels for c in p]


class ConverterTest(unittest.TestCase):
    def test_brightness_becomes_shades(self):
        data = png([rgb(BLACK, (40, 40, 40), GREY, (170, 170, 170), WHITE)])
        self.assertEqual(converter.frame(data, 32), 'frame: ".1234";')

    def test_every_filter_type_decodes(self):
        rows = [rgb(WHITE, BLACK, GREY, WHITE), rgb(GREY, WHITE, BLACK, GREY), rgb(BLACK, GREY, WHITE, BLACK), rgb(WHITE, WHITE, BLACK, GREY), rgb(GREY, BLACK, BLACK, WHITE)]
        expected = 'frame: "4.24" "24.2" ".24." "44.2" "2..4";'
        for kind in range(5):
            with self.subTest(kind):
                self.assertEqual(converter.frame(png(rows, filters=(kind,)), 32), expected)
        self.assertEqual(converter.frame(png(rows, filters=(0, 1, 2, 3, 4)), 32), expected)

    def test_transparent_pixels_stay_empty(self):
        data = png([[255, 255, 255, 255, 255, 255, 255, 0, 255, 255, 255, 127, 255, 255, 255, 128]], colour=6)
        self.assertEqual(converter.frame(data, 32), 'frame: "4..4";')

    def test_greyscale_with_and_without_alpha(self):
        self.assertEqual(converter.frame(png([[0, 255], [120, 31]], colour=0), 32), 'frame: ".4" "2.";')
        self.assertEqual(converter.frame(png([[255, 255, 255, 0]], colour=4), 32), 'frame: "4.";')

    def test_threshold_moves_the_cut(self):
        data = png([rgb((40, 40, 40), GREY, WHITE)])
        self.assertEqual(converter.frame(data, 0), 'frame: "124";')
        self.assertEqual(converter.frame(data, 130), 'frame: "..4";')
        self.assertEqual(converter.frame(data, 255), 'frame: "..1";')

    def test_largest_frame_fits_a_backdrop(self):
        line = converter.frame(png([rgb(*[WHITE] * 120)] * 60), 32)
        self.assertEqual(line.count('"'), 120)
        layers = store.backdrop_layers(f'@tarn-backdrop {{ name: "T"; author: "T"; version: "1"; }}\n@tarn-layer sprite {{ style: tiles; {line} }}\n', whole_file=True)
        self.assertEqual([layer["type"] for layer in layers], ["sprite"])

    def test_unsupported_images_are_refused_clearly(self):
        good = png([rgb(WHITE)])
        cases = {
            "palette": (png([[0]], colour=3), "without a palette"),
            "16-bit": (png([[0, 0, 0, 0, 0, 0]], depth=16), "16-bit"),
            "interlaced": (png([rgb(WHITE)], interlace=1), "interlac"),
            "too wide": (png([rgb(*[WHITE] * 121)]), "121x1; a frame is at most 120x60"),
            "too tall": (png([rgb(WHITE)] * 61), "1x61; a frame is at most 120x60"),
            "not a PNG": (b"GIF89a" + good[6:], "not a PNG"),
            "bad checksum": (good[:-5] + b"\x00" + good[-4:], "truncated or damaged"),
            "truncated": (good[:-12], "truncated or damaged"),
            "no header": (converter.SIGNATURE + chunk(b"IEND", b""), "no image header"),
            "short data": (converter.SIGNATURE + chunk(b"IHDR", good[16:29]) + chunk(b"IDAT", zlib.compress(b"\x00\xff")) + chunk(b"IEND", b""), "damaged"),
        }
        for name, (data, reason) in cases.items():
            with self.subTest(name):
                with self.assertRaisesRegex(converter.Unsupported, reason):
                    converter.frame(data, 32)

    def test_several_images_give_several_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp, "a.png"), Path(tmp, "b.png")
            a.write_bytes(png([rgb(WHITE, BLACK)]))
            b.write_bytes(png([rgb(BLACK, WHITE)]))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(converter.main([str(a), str(b), "--threshold", "10"]), 0)
            self.assertEqual(out.getvalue(), 'frame: "4.";\nframe: ".4";\n')

    def test_cli_names_the_refused_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp, "bad.png")
            bad.write_bytes(png([[0]], colour=3))
            result = subprocess.run([sys.executable, "-I", str(TOOL), str(bad)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, "")
            self.assertTrue(result.stderr.startswith(f"png-to-frame: {bad}: only 8-bit"), result.stderr)
            refused = subprocess.run([sys.executable, "-I", str(TOOL), "--threshold", "256", str(bad)], capture_output=True, text=True)
            self.assertEqual(refused.returncode, 2)
            self.assertIn("must be 0 to 255", refused.stderr)


if __name__ == "__main__":
    unittest.main()
