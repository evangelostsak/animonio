import random
import unittest
from typing import cast

from PIL import Image, ImageDraw

from animonio.generation import cutout
from animonio.spec.character import Anchors, Point
from animonio.spec.generation import Box, Regions


def pattern(size: tuple[int, int], seed: int) -> Image.Image:
    # Exception: the pattern needs the same rectangles from the same seed, not unpredictable ones.
    rng = random.Random(seed)  # noqa: S311
    image = Image.new("RGB", size, (128, 128, 128))
    draw = ImageDraw.Draw(image)
    for _ in range(40):
        left, top = rng.randrange(size[0]), rng.randrange(size[1])
        width, height = rng.randrange(10, 60), rng.randrange(10, 60)
        colour = (rng.randrange(256), rng.randrange(256), rng.randrange(256))
        draw.rectangle((left, top, left + width, top + height), fill=colour)
    return image


def shifted(image: Image.Image, shift: tuple[int, int]) -> Image.Image:
    moved = Image.new(image.mode, image.size, (128, 128, 128))
    moved.paste(image, shift)
    return moved


def cells(size: tuple[int, int], changes: dict[tuple[int, int], int]) -> Image.Image:
    diff = Image.new("L", size, 0)
    draw = ImageDraw.Draw(diff)
    for (x, y), value in changes.items():
        draw.rectangle((x * 8, y * 8, x * 8 + 7, y * 8 + 7), fill=value)
    return diff


def blob(columns: range, rows: range, value: int = 255) -> dict[tuple[int, int], int]:
    return {(x, y): value for x in columns for y in rows}


def reference_score(
    base: Image.Image, variant: Image.Image, shift: tuple[int, int], window: Box
) -> float:
    dx, dy = shift
    differences = [
        max(
            abs(first - second)
            for first, second in zip(
                cast("tuple[int, ...]", base.getpixel((x, y))),
                cast("tuple[int, ...]", variant.getpixel((x - dx, y - dy))),
                strict=True,
            )
        )
        for y in range(window.top, window.bottom)
        for x in range(window.left, window.right)
        if 0 <= x - dx < variant.width and 0 <= y - dy < variant.height
    ]
    return sum(differences) / len(differences)


def stripes(size: tuple[int, int], first: int, *, across: bool) -> Image.Image:
    image = Image.new("RGB", size)
    draw = ImageDraw.Draw(image)
    for line in range(first, size[0] if across else size[1], 2):
        shape = (line, 0, line, size[1]) if across else (0, line, size[0], line)
        draw.line(shape, fill=(255, 255, 255))
    return image


class CodecTest(unittest.TestCase):
    def test_png_bytes_of_any_mode_decode_as_rgba(self) -> None:
        image = Image.new("RGBA", (4, 3), (10, 20, 30, 40))
        data = cutout.encode(image)
        self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
        decoded = cutout.decode(data)
        self.assertEqual((decoded.mode, decoded.size), ("RGBA", (4, 3)))
        self.assertEqual(decoded.tobytes(), image.tobytes())
        for mode in ("RGB", "L", "P"):
            with self.subTest(mode=mode):
                other = cutout.decode(cutout.encode(Image.new(mode, (2, 2))))
                self.assertEqual((other.mode, other.getpixel((0, 0))), ("RGBA", (0, 0, 0, 255)))

    def test_bytes_that_are_no_image_or_a_cut_off_image_are_refused(self) -> None:
        data = cutout.encode(pattern((64, 64), 1))
        for broken in (b"not a png", data[:100]):
            with self.subTest(size=len(broken)), self.assertRaises(cutout.ImageError) as raised:
                cutout.decode(broken)
            self.assertEqual(str(raised.exception), "is not a readable image")

    def test_clearing_a_layer_blanks_the_colour_of_every_hidden_pixel(self) -> None:
        layer = Image.new("RGBA", (5, 1))
        layer.putdata(
            [(10, 20, 30, 0), (10, 20, 30, 1), (40, 50, 60, 255), (1, 1, 1, 0), (7, 250, 3, 37)]
        )
        self.assertEqual(
            list(cutout.cleared(layer).get_flattened_data()),
            [(0, 0, 0, 0), (10, 20, 30, 1), (40, 50, 60, 255), (0, 0, 0, 0), (7, 250, 3, 37)],
        )

    def test_a_blank_layer_is_transparent_black(self) -> None:
        layer = cutout.blank((3, 2))
        self.assertEqual((layer.mode, layer.size), ("RGBA", (3, 2)))
        self.assertEqual(set(layer.get_flattened_data()), {(0, 0, 0, 0)})


class DifferenceTest(unittest.TestCase):
    def test_the_difference_of_a_pixel_is_its_largest_colour_difference(self) -> None:
        first = Image.new("RGBA", (4, 1), (0, 0, 0, 255))
        second = Image.new("RGBA", (4, 1))
        second.putdata([(60, 10, 10, 255), (10, 50, 30, 0), (10, 20, 70, 9), (0, 0, 0, 0)])
        self.assertEqual(
            list(cutout.difference(first, second).get_flattened_data()), [60, 50, 70, 0]
        )

    def test_a_score_is_the_mean_difference_where_the_shifted_variant_covers_the_window(
        self,
    ) -> None:
        base, variant = pattern((16, 12), 6), pattern((16, 12), 7)
        windows = [cutout.whole(base), Box(left=3, top=2, right=11, bottom=12)]
        for shift in ((0, 0), (2, 1), (-3, 2), (1, -4), (-2, -3)):
            for window in windows:
                with self.subTest(shift=shift, window=window):
                    self.assertAlmostEqual(
                        cutout.score(base, variant, shift, window),
                        reference_score(base, variant, shift, window),
                    )

    def test_the_whole_window_covers_every_pixel(self) -> None:
        self.assertEqual(
            cutout.whole(Image.new("RGB", (5, 3))), Box(left=0, top=0, right=5, bottom=3)
        )

    def test_a_shift_that_lines_the_variant_up_scores_0(self) -> None:
        base = pattern((16, 12), 8)
        variant = shifted(base, (2, -1))
        self.assertEqual(cutout.score(base, variant, (-2, 1), cutout.whole(base)), 0)
        self.assertGreater(cutout.score(base, variant, (0, 0), cutout.whole(base)), 0)

    def test_a_change_keeps_the_base_where_the_shifted_variant_does_not_reach(self) -> None:
        base = Image.new("RGB", (16, 8), (0, 0, 0))
        variant = Image.new("RGB", (16, 8), (255, 255, 255))
        diff = cutout.change(base, variant, (4, 0))
        self.assertEqual(diff.getbbox(), (4, 0, 16, 8))
        self.assertEqual(set(diff.crop((4, 0, 16, 8)).get_flattened_data()), {255})
        self.assertEqual(base.getpixel((5, 0)), (0, 0, 0))


class AlignTest(unittest.TestCase):
    def test_a_search_finds_the_best_shift_within_its_radius(self) -> None:
        base = pattern((96, 96), 2)
        variant = shifted(base, (3, -2))
        whole = cutout.whole(base)
        self.assertEqual(cutout.search(base, variant, whole, (0, 0), 3), (-3, 2))
        self.assertEqual(cutout.search(base, variant, whole, (-2, 1), 1), (-3, 2))
        self.assertNotEqual(cutout.search(base, variant, whole, (0, 0), 2), (-3, 2))

    def test_a_search_reaches_its_radius_on_every_side_and_no_further(self) -> None:
        base = pattern((96, 96), 9)
        whole = cutout.whole(base)
        for best in ((2, 0), (-2, 0), (0, 2), (0, -2)):
            with self.subTest(best=best):
                variant = shifted(base, (-best[0], -best[1]))
                self.assertEqual(cutout.search(base, variant, whole, (0, 0), 2), best)
        for beyond in ((3, 0), (-3, 0), (0, 3), (0, -3)):
            with self.subTest(beyond=beyond):
                variant = shifted(base, (-beyond[0], -beyond[1]))
                self.assertNotEqual(cutout.search(base, variant, whole, (0, 0), 2), beyond)

    def test_equal_scores_keep_the_nearest_shift_then_the_one_up_or_left(self) -> None:
        flat = Image.new("RGB", (32, 32), (9, 9, 9))
        for centre in ((0, 0), (2, -1), (-3, 4)):
            with self.subTest(centre=centre):
                self.assertEqual(cutout.search(flat, flat, cutout.whole(flat), centre, 2), centre)
        for across, expected in ((True, (-1, 0)), (False, (0, -1))):
            with self.subTest(across=across):
                base = stripes((16, 16), 0, across=across)
                variant = stripes((16, 16), 1, across=across)
                self.assertEqual(
                    cutout.search(base, variant, cutout.whole(base), (0, 0), 1), expected
                )

    def test_alignment_undoes_shifts_up_to_a_fiftieth_of_the_longer_side(self) -> None:
        base = pattern((240, 400), 3)
        for shift in ((0, 0), (1, 0), (-2, 1), (5, -3), (-7, 6), (10, -9), (-10, 10)):
            with self.subTest(shift=shift):
                variant = shifted(base, shift)
                self.assertEqual(
                    cutout.align(base, variant, cutout.whole(base)), (-shift[0], -shift[1])
                )

    def test_a_shift_beyond_the_reach_is_not_found(self) -> None:
        base = pattern((240, 400), 4)
        self.assertNotEqual(
            cutout.align(base, shifted(base, (0, 11)), cutout.whole(base)), (0, -11)
        )
        small = pattern((240, 360), 4)
        self.assertNotEqual(
            cutout.align(small, shifted(small, (0, 9)), cutout.whole(small)), (0, -9)
        )

    def test_a_window_aligns_on_its_area_alone(self) -> None:
        base = pattern((200, 200), 5)
        variant = shifted(base, (4, 4))
        ImageDraw.Draw(variant).rectangle((0, 100, 199, 199), fill=(0, 0, 0))
        window = Box(left=20, top=20, right=180, bottom=90)
        self.assertEqual(cutout.align(base, variant, window), (-4, -4))


class CellTest(unittest.TestCase):
    def test_a_cell_changes_when_its_mean_difference_is_above_24(self) -> None:
        diff = cells((32, 16), {(1, 0): 25, (2, 1): 24, (0, 1): 23})
        ImageDraw.Draw(diff).rectangle((24, 8, 27, 15), fill=50)
        self.assertEqual(cutout.changed(diff), {(1, 0), (3, 1)})

    def test_components_join_cells_that_share_an_edge(self) -> None:
        found = cutout.components(
            {
                (0, 1),
                (1, 1),
                (1, 0),
                (9, 2),
                (10, 2),
                (11, 2),
                (11, 1),
                (11, 0),
                (10, 0),
                (5, 5),
                (6, 6),
            }
        )
        self.assertEqual(
            found,
            [
                {(9, 2), (10, 2), (11, 2), (11, 1), (11, 0), (10, 0)},
                {(0, 1), (1, 1), (1, 0)},
                {(5, 5)},
                {(6, 6)},
            ],
        )
        self.assertEqual(cutout.components(set()), [])

    def test_the_majority_keeps_cells_that_change_in_at_least_half_the_shapes(self) -> None:
        size = (32, 8)
        three = [
            cells(size, {(0, 0): 255, (1, 0): 255, (2, 0): 255}),
            cells(size, {(0, 0): 255, (1, 0): 255}),
            cells(size, {(0, 0): 255, (3, 0): 255}),
        ]
        self.assertEqual(cutout.majority(three), {(0, 0), (1, 0)})
        two = [cells(size, {(0, 0): 255}), cells(size, {(1, 0): 255})]
        self.assertEqual(cutout.majority(two), {(0, 0), (1, 0)})

    def test_a_part_touches_a_core_it_overlaps_or_borders(self) -> None:
        core = {(4, 4)}
        for part in ({(4, 4)}, {(5, 4)}, {(3, 4)}, {(4, 5)}, {(4, 3)}):
            with self.subTest(part=part):
                self.assertTrue(cutout.touches(part, core))
        self.assertFalse(cutout.touches({(5, 5), (6, 4)}, core))

    def test_growing_adds_every_changed_area_of_a_shape_that_touches_the_core(self) -> None:
        size = (64, 64)
        diffs = [
            cells(size, {(2, 2): 255, (2, 3): 255, (7, 7): 255}),
            cells(size, {(3, 2): 255, (5, 5): 255}),
        ]
        self.assertEqual(cutout.grown({(2, 2)}, diffs, 0), {(2, 2), (2, 3), (3, 2)})
        self.assertEqual(cutout.grown({(2, 2)}, diffs, 16), {(2, 2), (2, 3), (3, 2)})
        self.assertEqual(cutout.grown({(2, 2)}, diffs, 17), {(2, 2), (2, 3)})

    def test_a_span_and_its_padding_stay_on_the_canvas(self) -> None:
        self.assertEqual(cutout.span({(1, 2), (3, 5)}), (8, 16, 32, 48))
        self.assertEqual(
            cutout.padded((8, 8, 32, 32), (40, 44)), Box(left=0, top=0, right=40, bottom=44)
        )
        self.assertEqual(
            cutout.padded((40, 40, 48, 48), (100, 100)),
            Box(left=24, top=24, right=64, bottom=64),
        )


class RegionsTest(unittest.TestCase):
    size = (256, 256)

    def mouths(self) -> list[Image.Image]:
        core = blob(range(14, 18), range(20, 22))
        return [
            cells(self.size, core),
            cells(self.size, core | blob(range(15, 17), range(22, 25)) | {(2, 30): 255}),
            cells(self.size, core),
            cells(self.size, {}),
        ]

    def test_the_regions_are_padded_boxes_around_the_mouth_shapes_and_the_closed_eyes(
        self,
    ) -> None:
        eyes = blob(range(10, 13), range(10, 12)) | blob(range(19, 22), range(10, 12))
        noise = {(30, 2): 255, (16, 26): 255} | blob(range(2, 7), range(25, 28))
        found = cutout.regions(cells(self.size, eyes | noise), self.mouths())
        self.assertEqual(
            found,
            Regions(
                eyes=Box(left=64, top=64, right=192, bottom=112),
                mouth=Box(left=96, top=144, right=160, bottom=216),
            ),
        )

    def test_the_eye_region_ends_where_the_mouth_region_begins(self) -> None:
        eyes = blob(range(13, 19), range(16, 19))
        found = cutout.regions(cells(self.size, eyes), self.mouths())
        self.assertEqual(found.eyes, Box(left=88, top=112, right=168, bottom=156))
        self.assertEqual(found.mouth, Box(left=96, top=156, right=160, bottom=216))

    def test_small_eye_areas_beside_a_large_one_are_left_out(self) -> None:
        eyes = (
            blob(range(10, 14), range(10, 12)) | blob(range(20, 22), range(10, 11)) | {(25, 5): 255}
        )
        found = cutout.regions(cells(self.size, eyes), self.mouths())
        self.assertEqual(found.eyes, Box(left=64, top=64, right=192, bottom=112))
        smaller = blob(range(10, 14), range(10, 12)) | blob(range(20, 21), range(10, 11))
        found = cutout.regions(cells(self.size, smaller), self.mouths())
        self.assertEqual(found.eyes, Box(left=64, top=64, right=128, bottom=112))
        under = blob(range(10, 13), range(9, 12)) | blob(range(20, 22), range(10, 11))
        found = cutout.regions(cells(self.size, under), self.mouths())
        self.assertEqual(found.eyes, Box(left=64, top=56, right=120, bottom=112))

    def test_eyes_in_the_row_just_above_the_mouth_belong_to_the_eye_region(self) -> None:
        eyes = blob(range(13, 19), range(18, 20))
        found = cutout.regions(cells(self.size, eyes), self.mouths())
        self.assertEqual(
            found,
            Regions(
                eyes=Box(left=88, top=128, right=168, bottom=160),
                mouth=Box(left=96, top=160, right=160, bottom=216),
            ),
        )

    def test_a_mouth_shape_that_also_redraws_the_eyes_grows_the_mouth_only_below_them(
        self,
    ) -> None:
        eyes = blob(range(10, 13), range(10, 12)) | blob(range(19, 22), range(10, 12))
        redrawn = blob(range(10, 22), range(10, 12)) | blob(range(16, 17), range(12, 20))
        mouths = [
            *self.mouths()[:3],
            cells(self.size, blob(range(14, 18), range(20, 22)) | redrawn),
        ]
        found = cutout.regions(cells(self.size, eyes), mouths)
        self.assertEqual(
            found,
            Regions(
                eyes=Box(left=64, top=64, right=192, bottom=96),
                mouth=Box(left=96, top=96, right=160, bottom=216),
            ),
        )

    def test_unchanged_mouths_or_eyes_cannot_place_a_region(self) -> None:
        eyes = cells(self.size, blob(range(10, 13), range(10, 12)))
        with self.assertRaises(cutout.RegionError) as raised:
            cutout.regions(eyes, [*[cells(self.size, {})] * 3, cells(self.size, {(1, 1): 255})])
        self.assertEqual(str(raised.exception), "the mouth shapes do not differ from the base")
        below = cells(
            self.size, blob(range(10, 13), range(26, 28)) | blob(range(14, 18), range(20, 21))
        )
        with self.assertRaises(cutout.RegionError) as raised:
            cutout.regions(below, self.mouths())
        self.assertEqual(
            str(raised.exception), "the closed eyes do not differ from the base above the mouth"
        )

    def test_the_face_window_spans_both_regions(self) -> None:
        found = Regions(
            eyes=Box(left=40, top=10, right=90, bottom=30),
            mouth=Box(left=50, top=30, right=100, bottom=60),
        )
        self.assertEqual(cutout.face(found), Box(left=40, top=10, right=100, bottom=60))
        swapped = Regions(eyes=found.mouth, mouth=found.eyes)
        self.assertEqual(cutout.face(swapped), Box(left=40, top=30, right=100, bottom=30))


class LayerTest(unittest.TestCase):
    def test_a_mask_is_a_feathered_box(self) -> None:
        drawn = cutout.mask((64, 48), Box(left=16, top=8, right=48, bottom=40))
        self.assertEqual(drawn.mode, "L")
        self.assertEqual(
            [drawn.getpixel((x, 24)) for x in (0, 8, 12, 15, 16, 20, 32, 47, 51, 63)],
            [0, 7, 51, 116, 139, 220, 255, 139, 51, 0],
        )
        self.assertEqual(
            [drawn.getpixel((32, y)) for y in (0, 4, 7, 8, 39, 40, 47)],
            [8, 51, 116, 139, 139, 116, 8],
        )

    def test_a_patch_moves_a_cut_out_and_fades_it_with_the_mask(self) -> None:
        image = Image.new("RGBA", (4, 1))
        image.putdata([(10, 0, 0, 255), (20, 0, 0, 255), (30, 0, 0, 0), (40, 0, 0, 200)])
        moved = cutout.moved(image, (1, 0))
        self.assertEqual(
            list(moved.get_flattened_data()),
            [(0, 0, 0, 0), (10, 0, 0, 255), (20, 0, 0, 255), (30, 0, 0, 0)],
        )
        region = Image.new("L", (4, 1))
        region.putdata([255, 128, 255, 0])
        self.assertEqual(
            list(cutout.masked(image, region).get_flattened_data()),
            [(10, 0, 0, 255), (20, 0, 0, 128), (30, 0, 0, 0), (40, 0, 0, 0)],
        )
        self.assertEqual(
            list(cutout.patch(image, (1, 0), region).get_flattened_data()),
            [(0, 0, 0, 0), (10, 0, 0, 128), (20, 0, 0, 255), (30, 0, 0, 0)],
        )
        self.assertEqual(image.getpixel((3, 0)), (40, 0, 0, 200))


class AnchorTest(unittest.TestCase):
    def test_the_anchors_sit_in_the_regions_and_the_pivot_below_the_mouth(self) -> None:
        found = Regions(
            eyes=Box(left=0, top=0, right=10, bottom=10),
            mouth=Box(left=4, top=20, right=11, bottom=31),
        )
        self.assertEqual(cutout.centre(found.mouth), Point(x=7.5, y=25.5))
        self.assertEqual(
            cutout.anchors(found, 100),
            Anchors(
                head_pivot=Point(x=7.5, y=46.0),
                eyes=Point(x=5.0, y=5.0),
                mouth=Point(x=7.5, y=25.5),
            ),
        )
        self.assertEqual(cutout.anchors(found, 40).head_pivot, Point(x=7.5, y=40))
        self.assertEqual(cutout.anchors(found, 46).head_pivot, Point(x=7.5, y=46))
