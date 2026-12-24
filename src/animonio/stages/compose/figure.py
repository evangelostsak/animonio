from __future__ import annotations

import json
from typing import TYPE_CHECKING

from animonio.character.figure.contract import REST_MOUTH, SIDES, STANCE
from animonio.stages.compose.inputs import ComposeError
from animonio.stages.compose.schedule import wave
from animonio.stages.compose.tracks import mouths, steps

if TYPE_CHECKING:
    from collections.abc import Sequence

    from animonio.character.figure.contract import Turn
    from animonio.character.figure.definition import Hand
    from animonio.character.figure.files import Figure
    from animonio.stages.compose.schedule import Schedule
    from animonio.stages.compose.tracks import Keys, Spoken

MODULES = {
    "three": "three/three.module.js",
    "./utils/BufferGeometryUtils.js": "three/buffer-geometry-utils.js",
    "./utils/SkeletonUtils.js": "three/skeleton-utils.js",
}
THREE = (
    "figure.js",
    "three/gltf-loader.js",
    "three/mit.txt",
    "three/outline-effect.js",
    "three/three.core.js",
    *MODULES.values(),
)
VIEW = {"position": [0, 1.0, 3.03], "target": [0, 0.6, 0], "fov": 26}
CLOSED = "eyes/closed"
SILENT = f"mouth/{REST_MOUTH}"
CHEST_DEGREES = -1.2
NECK_DEGREES = 0.8
PLACES = 3
BENT = {"Index": "index", "Middle": "middle", "Little": "little"}


def import_map() -> str:
    imports = {name: f"./{path}" for name, path in MODULES.items()}
    return f'<script type="importmap">{json.dumps({"imports": imports})}</script>'


def outfit(where: str, ref: str, figure: Figure, chosen: str | None) -> str:
    outfits = figure.wardrobe.outfits
    if chosen is None:
        return next(iter(outfits))
    if chosen not in outfits:
        message = f"{where}: {ref} has no outfit {chosen!r}, expected one of: {', '.join(outfits)}"
        raise ComposeError(message)
    return chosen


def bent(hand: Hand) -> dict[str, Turn]:
    turns: dict[str, Turn] = {}
    for side in SIDES:
        sign = -1 if side == "left" else 1
        turns[f"{side}Thumb"] = (0, sign * hand.thumb, 0, 0)
        for finger, field in BENT.items():
            for joint in (1, 2):
                turns[f"{side}{finger}{joint}"] = (0, 0, sign * getattr(hand, field), 0)
    return turns


def breathing(timing: Schedule, start: int, end: int, fps: int) -> dict[str, Keys[Turn]]:
    lift = [(frame, wave(timing, frame, fps)) for frame in range(start, end)]
    still: Turn = (0, 0, 0, 0)
    return {
        bone: steps(
            [
                (0, still),
                *(
                    (frame, (round(degrees * height, PLACES) + 0.0, 0, 0, 0))
                    for frame, height in lift
                ),
            ]
        )
        for bone, degrees in (("chest", CHEST_DEGREES), ("neck", NECK_DEGREES))
    }


def turns(hand: Hand, timing: Schedule, window: tuple[int, int], fps: int) -> dict[str, Keys[Turn]]:
    start, end = window
    held = {bone: [(0, turn)] for bone, turn in (STANCE | bent(hand)).items()}
    return held | breathing(timing, start, end, fps)


def shapes(lines: Sequence[Spoken], timing: Schedule, fps: int) -> dict[str, Keys[int]]:
    spoken = mouths(lines, SILENT, fps)
    blinks = [key for closed, opened in timing.blinks for key in ((closed, 1), (opened, 0))]
    tracks = {
        name: steps((frame, int(shape == name)) for frame, shape in spoken)
        for name in sorted({shape for _, shape in spoken} - {SILENT})
    }
    return tracks | ({CLOSED: steps([(0, 0), *blinks])} if blinks else {})
