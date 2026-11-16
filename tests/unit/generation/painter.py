from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, cast

from PIL import Image, ImageDraw

from animonio.generation import cutout, prompts

if TYPE_CHECKING:
    from collections.abc import Sequence

    from animonio.generation.workflow import Workflow

WHITE = (255, 255, 255)
SKIN = (230, 180, 140)
DARK = (30, 30, 30)
LIPS = (150, 40, 40)
OPEN_MOUTHS = ("c", "d")
MOUTHS = {
    "a": (0.10, 0.004),
    "b": (0.10, 0.016),
    "c": (0.10, 0.03),
    "d": (0.12, 0.06),
    "e": (0.07, 0.03),
    "f": (0.04, 0.03),
    "g": (0.10, 0.02),
    "h": (0.10, 0.04),
    "x": (0.10, 0.002),
}


def png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def outfit(seed: int) -> tuple[int, int, int]:
    return (40 + seed * 37 % 200, 120, 200 - seed * 53 % 150)


def eyes_at(size: tuple[int, int]) -> list[tuple[float, float, float, float]]:
    width, height = size
    radius = width * 0.025
    return [
        (
            width / 2 + side * width * 0.07 - radius,
            height * 0.27 - radius,
            width / 2 + side * width * 0.07 + radius,
            height * 0.27 + radius,
        )
        for side in (-1, 1)
    ]


def mouth_at(size: tuple[int, int], shape: str) -> tuple[float, float, float, float]:
    width, height = size
    across, down = MOUTHS[shape]
    return (
        width / 2 - width * across / 2,
        height * 0.37 - height * down / 2,
        width / 2 + width * across / 2,
        height * 0.37 + height * down / 2,
    )


def dress(
    draw: ImageDraw.ImageDraw, size: tuple[int, int], colour: tuple[int, ...], drop: int
) -> None:
    width, height = size
    draw.ellipse(
        (width * 0.3, height * 0.45 + drop, width * 0.7, height * 0.95 + drop), fill=colour
    )
    for row in range(int(height * 0.5) + drop, int(height * 0.9) + drop, 10):
        draw.line((width * 0.35, row, width * 0.65, row), fill=DARK, width=3)


def character(size: tuple[int, int], seed: int) -> Image.Image:
    width, height = size
    image = Image.new("RGB", size, WHITE)
    draw = ImageDraw.Draw(image)
    dress(draw, size, outfit(seed), 0)
    draw.ellipse((width * 0.3, height * 0.12, width * 0.7, height * 0.48), fill=SKIN)
    for eye in eyes_at(size):
        draw.ellipse(eye, fill=DARK)
    draw.ellipse(mouth_at(size, "x"), fill=LIPS)
    return image


def wipe(draw: ImageDraw.ImageDraw, box: tuple[float, float, float, float]) -> None:
    left, top, right, bottom = box
    draw.rectangle((left - 2, top - 2, right + 2, bottom + 2), fill=SKIN)


def edited(image: Image.Image, instruction: str) -> Image.Image:
    copy = image.copy()
    draw = ImageDraw.Draw(copy)
    if instruction == prompts.EYES:
        for eye in eyes_at(image.size):
            wipe(draw, eye)
            middle = (eye[1] + eye[3]) / 2
            draw.line((eye[0], middle, eye[2], middle), fill=DARK, width=2)
    for shape in MOUTHS:
        if instruction == prompts.mouth(shape):
            wipe(draw, mouth_at(image.size, "d"))
            draw.ellipse(mouth_at(image.size, shape), fill=LIPS)
            if shape in OPEN_MOUTHS:
                for left, top, right, bottom in eyes_at(image.size):
                    draw.ellipse(
                        (left + 2, top + 2, (left + right) / 2, (top + bottom) / 2), fill=WHITE
                    )
    if instruction.startswith("Change only the body pose"):
        return posed(image)
    return copy


def posed(image: Image.Image) -> Image.Image:
    width, height = image.size
    body = cast("tuple[int, ...]", image.getpixel((width // 3, int(height * 0.8))))
    pose = Image.new("RGB", image.size, WHITE)
    draw = ImageDraw.Draw(pose)
    dress(draw, image.size, body, 6)
    head = Image.new("L", image.size)
    ImageDraw.Draw(head).ellipse((width * 0.3, height * 0.12, width * 0.7, height * 0.48), fill=255)
    pose.paste(image, (0, 0), head)
    draw.rectangle((width * 0.62, height * 0.2, width * 0.68, height * 0.55), fill=SKIN)
    return pose


def shifted(image: Image.Image, shift: tuple[int, int]) -> Image.Image:
    moved = Image.new("RGB", image.size, WHITE)
    moved.paste(image, shift)
    return moved


def cut_out(image: Image.Image) -> Image.Image:
    rgba = image.convert("RGBA")
    away = cutout.difference(image, Image.new("RGB", image.size, WHITE))
    rgba.putalpha(away.point(lambda value: 255 if value else 0))
    return rgba


@dataclass
class Painter:
    shift: tuple[int, int] = (0, 0)
    calls: list[tuple[str, dict[str, str], int]] = field(default_factory=list)

    def __call__(self, workflow: Workflow, inputs: Sequence[tuple[str, str]], seed: int) -> bytes:
        given = dict(inputs)
        folder = workflow.path.parent.name
        name = workflow.path.stem if folder == "workflows" else f"{folder}/{workflow.path.stem}"
        self.calls.append((name, given, seed))
        if name == "edit-in-place":
            with Image.open(Path(given["image"])) as source:
                image = source.convert("RGB")
            return png(shifted(edited(image, given["instruction"]), self.shift))
        if name == "remove-background":
            with Image.open(Path(given["image"])) as source:
                return png(cut_out(source.convert("RGB")))
        return png(character((int(given["width"]), int(given["height"])), seed))
