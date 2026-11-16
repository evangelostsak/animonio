from __future__ import annotations

import io
from collections import Counter
from typing import TYPE_CHECKING

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat

from animonio.spec.character import Anchors, Point
from animonio.spec.generation import Box, Regions

if TYPE_CHECKING:
    from collections.abc import Sequence

CELL = 8
CHANGED = 24
PAD = 2
FEATHER = 4
REACH = 50
COARSE = 4
FULL = 255
PNG = "PNG"
UNREADABLE = "is not a readable image"
NO_MOUTH = "the mouth shapes do not differ from the base"
NO_EYES = "the closed eyes do not differ from the base above the mouth"

type Shift = tuple[int, int]
type Cell = tuple[int, int]
type Edges = tuple[int, int, int, int]


class ImageError(Exception):
    pass


class RegionError(Exception):
    pass


def decode(data: bytes) -> Image.Image:
    try:
        with Image.open(io.BytesIO(data)) as image:
            return image.convert("RGBA")
    except OSError:
        raise ImageError(UNREADABLE) from None


def encode(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format=PNG)
    return buffer.getvalue()


def blank(size: tuple[int, int]) -> Image.Image:
    return Image.new("RGBA", size)


def cleared(layer: Image.Image) -> Image.Image:
    return Image.alpha_composite(blank(layer.size), layer)


def difference(first: Image.Image, second: Image.Image) -> Image.Image:
    red, green, blue = ImageChops.difference(first.convert("RGB"), second.convert("RGB")).split()
    return ImageChops.lighter(ImageChops.lighter(red, green), blue)


def moved(image: Image.Image, shift: Shift) -> Image.Image:
    layer = blank(image.size)
    layer.paste(image, shift)
    return layer


def score(base: Image.Image, variant: Image.Image, shift: Shift, window: Box) -> float:
    dx, dy = shift
    box = (
        max(window.left, dx),
        max(window.top, dy),
        min(window.right, variant.width + dx),
        min(window.bottom, variant.height + dy),
    )
    first, second = base.crop(box), moved(variant, shift).crop(box)
    return float(ImageStat.Stat(difference(first, second)).mean[0])


def search(
    base: Image.Image, variant: Image.Image, window: Box, centre: Shift, radius: int
) -> Shift:
    x, y = centre
    shifts = sorted(
        (
            (x + dx, y + dy)
            for dy in range(-radius, radius + 1)
            for dx in range(-radius, radius + 1)
        ),
        key=lambda shift: abs(shift[0] - x) + abs(shift[1] - y),
    )
    return min(shifts, key=lambda shift: score(base, variant, shift, window))


def align(base: Image.Image, variant: Image.Image, window: Box) -> Shift:
    """Args:
    base: the base image.
    variant: an edit of the base of the same size.
    window: the area of the base that the variant has to match.

    Returns the shift that moves the variant onto the base, found coarsely on images scaled
    down by COARSE within a reach of the longer side divided by REACH, then refined.
    """
    reach = max(base.size) // REACH
    scaled = Box(
        left=window.left // COARSE,
        top=window.top // COARSE,
        right=window.right // COARSE,
        bottom=window.bottom // COARSE,
    )
    rough = search(base.reduce(COARSE), variant.reduce(COARSE), scaled, (0, 0), reach // COARSE)
    return search(base, variant, window, (rough[0] * COARSE, rough[1] * COARSE), COARSE // 2)


def whole(image: Image.Image) -> Box:
    return Box(left=0, top=0, right=image.width, bottom=image.height)


def change(base: Image.Image, variant: Image.Image, shift: Shift) -> Image.Image:
    overlaid = base.copy()
    overlaid.paste(variant, shift)
    return difference(base, overlaid)


def changed(diff: Image.Image) -> set[Cell]:
    columns, rows = diff.width // CELL, diff.height // CELL
    grid = diff.resize((columns, rows), Image.Resampling.BOX).tobytes()
    return {
        (index % columns, index // columns) for index, value in enumerate(grid) if value > CHANGED
    }


def around(cell: Cell) -> set[Cell]:
    x, y = cell
    return {cell, (x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)}


def component(start: Cell, cells: set[Cell]) -> set[Cell]:
    part = {start}
    # Exception: the loop always breaks once the part stops growing; bounding it by the cells
    # keeps a broken growth step from looping forever.
    for _ in cells:  # pragma: no branch
        reached = part | {near for cell in part for near in around(cell)} & cells
        if reached == part:
            break
        part = reached
    return part


def components(cells: set[Cell]) -> list[set[Cell]]:
    found: list[set[Cell]] = []
    for start in sorted(cells):
        if not any(start in part for part in found):
            found.append(component(start, cells))
    return sorted(found, key=len, reverse=True)


def majority(diffs: Sequence[Image.Image]) -> set[Cell]:
    counts = Counter(cell for diff in diffs for cell in changed(diff))
    return {cell for cell, count in counts.items() if count * 2 >= len(diffs)}


def touches(part: set[Cell], core: set[Cell]) -> bool:
    return any(around(cell) & core for cell in part)


def grown(core: set[Cell], diffs: Sequence[Image.Image], top: int) -> set[Cell]:
    found = set(core)
    for diff in diffs:
        for part in components({cell for cell in changed(diff) if cell[1] * CELL >= top}):
            if touches(part, core):
                found |= part
    return found


def span(cells: set[Cell]) -> Edges:
    columns = [x for x, _ in cells]
    rows = [y for _, y in cells]
    return (
        min(columns) * CELL,
        min(rows) * CELL,
        (max(columns) + 1) * CELL,
        (max(rows) + 1) * CELL,
    )


def padded(edges: Edges, size: tuple[int, int]) -> Box:
    left, top, right, bottom = edges
    margin = PAD * CELL
    return Box(
        left=max(left - margin, 0),
        top=max(top - margin, 0),
        right=min(right + margin, size[0]),
        bottom=min(bottom + margin, size[1]),
    )


def regions(eyes: Image.Image, mouths: Sequence[Image.Image]) -> Regions:
    """Args:
    eyes: the difference between the base and its closed eyes.
    mouths: the differences between the base and every mouth shape.

    Returns the eye region, which holds the large areas where the closed eyes differ from the
    base above the largest area where at least half of the mouth shapes differ from it, and the
    mouth region, which grows that area by every changed area of a shape below the eye region
    that touches it.
    """
    mouth_parts = components(majority(mouths))
    if not mouth_parts:
        raise RegionError(NO_MOUTH)
    core = mouth_parts[0]
    above = {cell for cell in changed(eyes) if (cell[1] + 1) * CELL <= span(core)[1]}
    eye_parts = components(above)
    if not eye_parts:
        raise RegionError(NO_EYES)
    kept = [part for part in eye_parts if len(part) * 4 >= len(eye_parts[0])]
    eye = span(set().union(*kept))
    # Exception: an edit model redraws the eyes in some mouth shapes, so a changed area that
    # reaches up into the eyes only grows the mouth below them.
    mouth = span(grown(core, mouths, eye[3]))
    middle = (eye[3] + mouth[1]) // 2
    eye_box, mouth_box = padded(eye, eyes.size), padded(mouth, eyes.size)
    return Regions(
        eyes=Box(
            left=eye_box.left,
            top=eye_box.top,
            right=eye_box.right,
            bottom=min(eye_box.bottom, middle),
        ),
        mouth=Box(
            left=mouth_box.left,
            top=max(mouth_box.top, middle),
            right=mouth_box.right,
            bottom=mouth_box.bottom,
        ),
    )


def face(found: Regions) -> Box:
    return Box(
        left=min(found.eyes.left, found.mouth.left),
        top=found.eyes.top,
        right=max(found.eyes.right, found.mouth.right),
        bottom=found.mouth.bottom,
    )


def mask(size: tuple[int, int], box: Box) -> Image.Image:
    drawn = Image.new("L", size)
    ImageDraw.Draw(drawn).rectangle((box.left, box.top, box.right - 1, box.bottom - 1), fill=FULL)
    return drawn.filter(ImageFilter.GaussianBlur(FEATHER))


def masked(image: Image.Image, region: Image.Image) -> Image.Image:
    layer = image.copy()
    layer.putalpha(ImageChops.multiply(image.getchannel("A"), region))
    return layer


def patch(image: Image.Image, shift: Shift, region: Image.Image) -> Image.Image:
    return masked(moved(image, shift), region)


def centre(box: Box) -> Point:
    return Point(x=(box.left + box.right) / 2, y=(box.top + box.bottom) / 2)


def anchors(found: Regions, height: int) -> Anchors:
    eyes, mouth = centre(found.eyes), centre(found.mouth)
    pivot = Point(x=mouth.x, y=min(2 * mouth.y - eyes.y, height))
    return Anchors(head_pivot=pivot, eyes=eyes, mouth=mouth)
