from collections.abc import Sequence
from pathlib import Path
from typing import Any

from animonio.character.figure.files import open_figure
from animonio.environment.definition import Environment
from animonio.environment.load import World
from animonio.spec.models import CharacterElement, Scene
from animonio.stages.compose.acting.camera import Filmed
from animonio.stages.compose.acting.direct import Role, Scenery, begun
from animonio.stages.compose.acting.lively.files import Library
from animonio.stages.compose.acting.lively.life import life
from animonio.stages.compose.acting.space import Space
from animonio.stages.compose.acting.stage import play
from animonio.stages.compose.schedule import Schedule
from animonio.stages.compose.tracks import Spoken
from animonio.stages.timeline.layout import LineTime, SceneTime
from tests.repository import ROOT
from tests.unit.environment.worlds import definition

DUMMY = open_figure(ROOT / "characters" / "dummy" / "v2", "dummy")
DOG = open_figure(ROOT / "characters" / "companions" / "dummy" / "v1", "companions/dummy")
LIBRARY = Library(None)
DOGS = ("rex", "sky")
MEADOW = Environment.model_validate(definition())
FPS = 10
SEED = 7
TIMED = SceneTime("walk", 100, 160, (LineTime("l01", 110, 120), LineTime("l02", 130, 150)))
SPACE = Space(16 / 9)


def character(*acts: dict[str, Any], **fields: object) -> dict[str, Any]:
    return {"type": "character", "character": "max", "acts": list(acts), **fields}


def dog(*acts: dict[str, Any], **fields: object) -> dict[str, Any]:
    return character(*acts, **{"character": "rex"} | fields)


def scenery(
    *elements: dict[str, Any],
    windows: dict[int, tuple[int, int]] | None = None,
    lines: tuple[Spoken, ...] = (),
    timing: Schedule | None = None,
    around: Environment | None = None,
    timed: SceneTime = TIMED,
    **fields: Sequence[dict[str, Any]],
) -> Scenery:
    """Args:
    elements: the elements of the scene, whose characters are all the dummy, or the dummy dog for
        those in DOGS, and do nothing on their own but where an element says how lively it is.
    windows: when an element is on screen, by its number, if not during the whole scene.
    lines: what every character says.
    timing: when every character blinks and how it breathes.
    around: the environment of the scene.
    timed: when the scene and its lines start and end, in frames of a video with 10 of them per
        second; from frame 100 to frame 160 when left out.
    fields: the camera, the situations, and the sounds of the scene.
    """
    said = [{"id": line.id, "voice": "narrator", "text": "Hi."} for line in timed.lines]
    scene = Scene.model_validate(
        {
            "id": "walk",
            "environment": None if around is None else "meadow@v1",
            "elements": [
                {"lively": 0} | element if element["type"] == "character" else element
                for element in elements
            ],
            "lines": said,
        }
        | {name: list(value) for name, value in fields.items()}
    )
    roles = {}
    for number, element in enumerate(scene.elements):
        if isinstance(element, CharacterElement):
            window = (windows or {}).get(number, (timed.start, timed.end))
            figure, outfit = (DOG, "light") if element.character in DOGS else (DUMMY, "plain")
            roles[number] = Role(
                element,
                figure,
                figure.wardrobe.worn(outfit, None),
                window,
                FPS,
                begun(f"elements[{number}]", element, timed, window, FPS),
                lines,
                timing or Schedule((), 4.0, 0.0),
                LIBRARY,
            )
    return Scenery(SPACE, scene, roles, life(SEED, scene, timed, FPS), around)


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
