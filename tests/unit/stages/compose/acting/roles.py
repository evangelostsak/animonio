from typing import Any

from animonio.character.figure.files import open_figure
from animonio.spec.models import CharacterElement, Scene
from animonio.stages.compose.acting.direct import Role, Scenery, begun
from animonio.stages.compose.acting.space import Space
from animonio.stages.compose.schedule import Schedule
from animonio.stages.compose.tracks import Spoken
from animonio.stages.timeline.layout import LineTime, SceneTime
from tests.repository import ROOT

DUMMY = open_figure(ROOT / "characters" / "dummy" / "v1", "dummy")
FPS = 10
TIMED = SceneTime("walk", 100, 160, (LineTime("l01", 110, 120), LineTime("l02", 130, 150)))
SPACE = Space(16 / 9)


def character(*acts: dict[str, Any], **fields: object) -> dict[str, Any]:
    return {"type": "character", "character": "max", "acts": list(acts), **fields}


def scenery(
    *elements: dict[str, Any],
    windows: dict[int, tuple[int, int]] | None = None,
    lines: tuple[Spoken, ...] = (),
    timing: Schedule | None = None,
) -> Scenery:
    """Args:
    elements: the elements of the scene, whose characters are all the dummy.
    windows: when an element is on screen, by its number, if not during the whole scene.
    lines: what every character says.
    timing: when every character blinks and how it breathes.

    Returns the scene from frame 100 to frame 160 of a video with 10 frames per second.
    """
    said = [{"id": line.id, "voice": "narrator", "text": "Hi."} for line in TIMED.lines]
    scene = Scene.model_validate({"id": "walk", "elements": list(elements), "lines": said})
    roles = {}
    for number, element in enumerate(scene.elements):
        if isinstance(element, CharacterElement):
            window = (windows or {}).get(number, (TIMED.start, TIMED.end))
            roles[number] = Role(
                element,
                DUMMY,
                "plain",
                window,
                FPS,
                begun(f"elements[{number}]", element, TIMED, window, FPS),
                lines,
                timing or Schedule((), 4.0, 0.0),
            )
    return Scenery(SPACE, scene, roles)
