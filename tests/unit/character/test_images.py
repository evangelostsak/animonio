import itertools
import struct
import tempfile
import unittest
from pathlib import Path

from animonio.character.images import (
    NO_ALPHA,
    NO_SVG_SIZE,
    NOT_PNG,
    NOT_SVG,
    NOT_WEBP,
    Image,
    ImageError,
    png_chunks,
    read,
    read_png,
    read_svg,
    read_webp,
    whole_pixels,
)
from tests.unit.character.samples.drawings import (
    png,
    png_chunk,
    riff,
    svg,
    webp_extended,
    webp_lossless,
    webp_lossy,
)


class WholePixelsTest(unittest.TestCase):
    def test_whole_numbers_with_or_without_px_are_pixels(self) -> None:
        self.assertEqual(whole_pixels("1024"), 1024)
        self.assertEqual(whole_pixels("7px"), 7)

    def test_anything_else_is_not_a_pixel_size(self) -> None:
        for value in (None, "", "0", "01", "1.5", "10mm", "100%", "px", " 10", "10 px"):
            with self.subTest(value=value):
                self.assertIsNone(whole_pixels(value))


class SvgTest(unittest.TestCase):
    def test_an_svg_has_its_pixel_size_and_is_always_transparent(self) -> None:
        self.assertEqual(read_svg(svg(640, 480, "body")), Image(640, 480, alpha=True))

    def test_a_document_without_the_svg_root_is_rejected(self) -> None:
        for data in (b"", b"<svg", b'<svg width="1" height="1"/>', b"<html/>"):
            with self.subTest(data=data), self.assertRaises(ImageError) as raised:
                read_svg(data)
            self.assertEqual(str(raised.exception), NOT_SVG)

    def test_an_svg_needs_both_sizes_in_whole_pixels(self) -> None:
        for size in ('width="10"', 'height="10"', 'width="10mm" height="10"'):
            with self.subTest(size=size), self.assertRaises(ImageError) as raised:
                read_svg(f'<svg xmlns="http://www.w3.org/2000/svg" {size}/>'.encode())
            self.assertEqual(str(raised.exception), NO_SVG_SIZE)

    def test_a_billion_laughs_entity_bomb_is_refused(self) -> None:
        names = "abcdefghi"
        entities = '<!ENTITY a "aaaaaaaaaa">' + "".join(
            f'<!ENTITY {name} "{f"&{previous};" * 10}">'
            for previous, name in itertools.pairwise(names)
        )
        bomb = (
            f'<!DOCTYPE svg [{entities}]><svg xmlns="http://www.w3.org/2000/svg" '
            'width="1" height="1">&i;</svg>'
        )
        with self.assertRaises(ImageError) as raised:
            read_svg(bomb.encode())
        self.assertEqual(str(raised.exception), NOT_SVG)


class PngTest(unittest.TestCase):
    def test_a_png_has_its_pixel_size(self) -> None:
        self.assertEqual(read_png(png(640, 480, 6, [])), Image(640, 480, alpha=True))

    def test_grey_and_colour_with_an_alpha_channel_are_transparent(self) -> None:
        for colour_type, alpha in ((0, False), (2, False), (3, False), (4, True), (6, True)):
            with self.subTest(colour_type=colour_type):
                self.assertEqual(read_png(png(2, 3, colour_type, [])).alpha, alpha)

    def test_a_transparency_chunk_makes_any_png_transparent(self) -> None:
        image = png(2, 3, 3, [png_chunk(b"PLTE", b"\0\0\0"), png_chunk(b"tRNS", b"\0")])
        self.assertTrue(read_png(image).alpha)

    def test_chunks_are_walked_by_their_lengths(self) -> None:
        image = png(2, 3, 2, [png_chunk(b"tEXt", b"tRNS inside text")])
        self.assertEqual(png_chunks(image), {b"IHDR", b"tEXt", b"IDAT", b"IEND"})
        self.assertFalse(read_png(image).alpha)

    def test_a_truncated_chunk_ends_the_walk(self) -> None:
        image = png(2, 3, 2, [])
        self.assertEqual(png_chunks(image[:-7]), {b"IHDR", b"IDAT"})
        self.assertEqual(png_chunks(image[:-4]), {b"IHDR", b"IDAT", b"IEND"})

    def test_a_chunk_length_past_the_end_of_the_file_ends_the_walk(self) -> None:
        image = png(2, 3, 2, [])[:33] + struct.pack(">I", 0x80000000) + b"tEXtab"
        self.assertEqual(png_chunks(image), {b"IHDR", b"tEXt"})

    def test_header_numbers_are_unsigned(self) -> None:
        self.assertEqual(
            read_png(png(0x80000000, 0xFFFFFFFF, 0xC6, [])),
            Image(0x80000000, 0xFFFFFFFF, alpha=False),
        )

    def test_anything_but_a_png_header_is_rejected(self) -> None:
        image = png(2, 3, 6, [])
        for data in (
            b"",
            image[:25],
            b"\x89PNG\r\n\x1a\r" + image[8:],
            image[:12] + b"IHDX" + image[16:],
        ):
            with self.subTest(data=data[:16]), self.assertRaises(ImageError) as raised:
                read_png(data)
            self.assertEqual(str(raised.exception), NOT_PNG)
        self.assertEqual(read_png(image[:26]), Image(2, 3, alpha=True))


class WebpTest(unittest.TestCase):
    def test_an_extended_webp_has_its_canvas_size_and_alpha_flag(self) -> None:
        self.assertEqual(
            read_webp(webp_extended(640, 480, alpha=True)), Image(640, 480, alpha=True)
        )
        self.assertEqual(
            read_webp(webp_extended(70000, 3, alpha=False)), Image(70000, 3, alpha=False)
        )

    def test_only_the_alpha_flag_of_an_extended_webp_counts(self) -> None:
        image = bytearray(webp_extended(2, 3, alpha=False))
        image[20] = 0xEF
        self.assertFalse(read_webp(bytes(image)).alpha)

    def test_a_lossless_webp_has_its_size_and_alpha_bit(self) -> None:
        self.assertEqual(
            read_webp(webp_lossless(640, 480, alpha=True)), Image(640, 480, alpha=True)
        )
        self.assertEqual(
            read_webp(webp_lossless(16384, 16384, alpha=False)), Image(16384, 16384, alpha=False)
        )

    def test_a_lossless_webp_of_an_unknown_version_is_rejected(self) -> None:
        for version in (0x20, 0x40, 0x80):
            image = bytearray(webp_lossless(5, 6, alpha=False))
            image[24] |= version
            with self.subTest(version=version), self.assertRaises(ImageError) as raised:
                read_webp(bytes(image))
            self.assertEqual(str(raised.exception), NOT_WEBP)

    def test_a_simple_lossy_webp_has_no_alpha_channel(self) -> None:
        with self.assertRaises(ImageError) as raised:
            read_webp(webp_lossy(640, 480))
        self.assertEqual(str(raised.exception), NO_ALPHA)

    def test_anything_but_a_webp_header_is_rejected(self) -> None:
        lossless = webp_lossless(2, 3, alpha=True)
        broken = (
            b"",
            lossless[:29],
            b"RIFX" + lossless[4:],
            lossless[:8] + b"WEBQ" + lossless[12:],
            lossless[:20] + b"\x2e" + lossless[21:],
            riff((b"ALPH", bytes(10))),
        )
        for data in broken:
            with self.subTest(data=data[:24]), self.assertRaises(ImageError) as raised:
                read_webp(data)
            self.assertEqual(str(raised.exception), NOT_WEBP)
        self.assertEqual(read_webp(lossless[:30]), Image(2, 3, alpha=True))


class ReadTest(unittest.TestCase):
    def test_a_layer_file_is_read_by_its_layer_format(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "layer"
            for layer_format, data in (
                ("svg", svg(4, 5, "a")),
                ("png", png(4, 5, 6, [])),
                ("webp", webp_lossless(4, 5, alpha=True)),
            ):
                with self.subTest(layer_format=layer_format):
                    path.write_bytes(data)
                    self.assertEqual(read(path, layer_format), Image(4, 5, alpha=True))
            with self.assertRaises(ImageError):
                read(path, "svg")
