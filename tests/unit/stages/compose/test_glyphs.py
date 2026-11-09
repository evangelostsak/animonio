import unittest

from animonio.stages.compose.glyphs import FAMILY, FONT, covered, missing, number, ranges


def u16(value: int) -> bytes:
    return value.to_bytes(2)


def u32(value: int) -> bytes:
    return value.to_bytes(4)


def record(tag: bytes, checksum: bytes, offset: int, length: int) -> bytes:
    return tag + checksum + u32(offset) + u32(length)


def encoding(platform: int, kind: int, offset: int) -> bytes:
    return u16(platform) + u16(kind) + u32(offset)


def subtable(declared: list[tuple[int, int]], *decoys: tuple[int, int]) -> bytes:
    groups = b"".join(u32(low) + u32(high) + u32(1) for low, high in (*declared, *decoys))
    return u16(12) + u16(0) + u32(0) + u32(0) + u32(len(declared)) + groups


def decoyed_font() -> bytes:
    header = b"\x00\x01\x00\x00" + u16(2) + bytes(6)
    directory = (
        record(b"head", bytes(4), 0, 0)
        + record(b"cmap", b"cmap", 60, 0)
        + record(b"cmap", bytes(4), 168, 0x0003000A)
    )
    cmap = u16(0) + u16(2) + encoding(3, 10, 28) + encoding(0, 3, 0x000A0000) + encoding(3, 10, 80)
    real = subtable([(0x41, 0x5A), (0x100, 0x17F)], (0x30, 0x39))
    other = subtable([(0x61, 0x7A)])
    decoy = u16(0) + u16(1) + encoding(3, 10, 12) + subtable([(0x20, 0x20)])
    return header + directory + cmap + real + other + decoy


class NumberTest(unittest.TestCase):
    def test_reads_an_unsigned_big_endian_number_of_the_given_size(self) -> None:
        self.assertEqual(number(b"\x00\xff\xfe\x01", 1, 2), 0xFFFE)
        self.assertEqual(number(b"\x00\xff\xfe\x01", 0, 4), 0x00FFFE01)


class RangesTest(unittest.TestCase):
    def test_reads_the_full_unicode_ranges_of_the_bundled_font(self) -> None:
        found = ranges(FONT.read_bytes())
        self.assertEqual(len(found), 788)
        self.assertEqual(found[:4], ((0, 0), (13, 13), (32, 126), (160, 304)))
        self.assertEqual(found[-1], (122639, 122654))

    def test_reads_only_the_declared_tables_encodings_and_groups(self) -> None:
        font = decoyed_font()
        self.assertEqual((len(font), font[60:64]), (208, bytes(2) + u16(2)))
        self.assertEqual(ranges(font), ((0x41, 0x5A), (0x100, 0x17F)))

    def test_a_font_needs_exactly_one_cmap_table_and_one_full_unicode_subtable(self) -> None:
        font = decoyed_font()
        for broken in (
            font[:4] + u16(3) + font[6:],
            font[:28] + b"cmaq" + font[32:],
            font[:62] + u16(3) + font[64:],
            font[:64] + u16(4) + font[66:],
        ):
            with self.subTest(broken=broken[:70]), self.assertRaises(ValueError):
                ranges(broken)

    def test_the_ranges_are_read_once(self) -> None:
        self.assertIs(covered(), covered())
        self.assertEqual(covered(), ranges(FONT.read_bytes()))


class MissingTest(unittest.TestCase):
    def test_the_bundled_font_is_noto_sans(self) -> None:
        self.assertEqual((FAMILY, FONT.name), ("Noto Sans", "noto-sans-regular.ttf"))

    def test_latin_greek_and_cyrillic_text_is_covered(self) -> None:
        self.assertEqual(missing("Hello, Wörld! 1. Ωμέγα € Привет & ©"), [])

    def test_uncovered_characters_are_listed_once_in_code_point_order(self) -> None:
        self.assertEqual(missing("日本 🙂 日"), ["日", "本", "🙂"])

    def test_line_breaks_need_no_glyph_but_tabs_do(self) -> None:
        self.assertEqual(missing("one\ntwo"), [])
        self.assertEqual(missing("one\ttwo"), ["\t"])

    def test_the_first_and_last_code_point_of_a_range_are_covered(self) -> None:
        self.assertEqual(missing(" ~" + chr(0xA0) + chr(0x130)), [])
        self.assertEqual(missing("\u001f\u007f"), ["\u001f", "\u007f"])
