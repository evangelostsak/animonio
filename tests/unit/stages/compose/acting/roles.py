from pathlib import Path
from typing import Any

from animonio.character.figure.files import open_figure
from animonio.environment.definition import Environment
from animonio.environment.load import World
from animonio.spec.models import CharacterElement, Scene
from animonio.stages.compose.acting.camera import Filmed
from animonio.stages.compose.acting.direct import Role, Scenery, begun
from animonio.stages.compose.acting.space import Space
from animonio.stages.compose.acting.stage import play
from animonio.stages.compose.schedule import Schedule
from animonio.stages.compose.tracks import Spoken
from animonio.stages.timeline.layout import LineTime, SceneTime
from tests.repository import ROOT
from tests.unit.environment.worlds import definition

DUMMY = open_figure(ROOT / "characters" / "dummy" / "v1", "dummy")
MEADOW = Environment.model_validate(definition())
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
    around: Environment | None = None,
    camera: tuple[dict[str, Any], ...] = (),
) -> Scenery:
    """Args:
    elements: the elements of the scene, whose characters are all the dummy.
    windows: when an element is on screen, by its number, if not during the whole scene.
    lines: what every character says.
    timing: when every character blinks and how it breathes.
    around: the environment of the scene.
    camera: what the camera does in it.

    Returns the scene from frame 100 to frame 160 of a video with 10 frames per second.
    """
    said = [{"id": line.id, "voice": "narrator", "text": "Hi."} for line in TIMED.lines]
    scene = Scene.model_validate(
        {
            "id": "walk",
            "environment": None if around is None else "meadow@v1",
            "camera": list(camera),
            "elements": list(elements),
            "lines": said,
        }
    )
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
    return Scenery(SPACE, scene, roles, around)


def filmed(
    *elements: dict[str, Any],
    camera: tuple[dict[str, Any], ...] = (),
    windows: dict[int, tuple[int, int]] | None = None,
    around: Environment = MEADOW,
    captions: bool = False,
) -> Filmed:
    """Returns the scene in an environment, with everything that its characters do."""
    made = scenery(*elements, windows=windows, around=around, camera=camera)
    cast = {number: play(made, number) for number in made.roles}
    world = World("meadow", Path("meadow/v1"), around, {}, {}, {})
    return Filmed(made, cast, TIMED, FPS, captions, world)
