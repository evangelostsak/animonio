import json
import math
import tempfile
import unittest
from pathlib import Path
from typing import Any

from animonio.environment.definition import Light
from animonio.environment.load import World
from animonio.spec.models import Project
from animonio.stages.compose.acting.surround import (
    clip_folder,
    clip_key,
    files,
    published,
    refs,
    sunward,
    surroundings,
    unfrozen,
    worlds,
)
from animonio.stages.timeline.layout import SceneTime
from tests.unit.environment.worlds import definition, frozen_world
from tests.unit.pipeline.documents import minimal

FOLDER = "environments/meadow/v1"
TIMED = SceneTime("walk", 100, 105, ())


class SurroundTest(unittest.TestCase):
    store: Path
    world: World
    clips: dict[str, list[Path]]

    @classmethod
    def setUpClass(cls) -> None:
        workspace = tempfile.TemporaryDirectory()
        cls.addClassCleanup(workspace.cleanup)
        cls.store = Path(workspace.name)
        cls.world = frozen_world(cls.store, "meadow")
        cls.clips = {
            "brook": [Path(f"brook/{number}.webp") for number in (1, 2)],
            "mill": [Path(f"mill/{number}.webp") for number in (1, 2, 3)],
        }

    def project(self, *environments: str | None) -> Project:
        document = minimal()
        document["scenes"] = [
            {"id": f"scene-{number}", "environment": ref, "min_duration": 1}
            for number, ref in enumerate(environments)
        ]
        return Project.model_validate(document)


class StoreTest(SurroundTest):
    def test_every_environment_is_named_once(self) -> None:
        project = self.project("meadow@v2", None, "hills@v1", "meadow@v2")
        self.assertEqual(refs(project), ["hills@v1", "meadow@v2"])

    def test_environments_that_are_not_frozen_are_reported(self) -> None:
        self.assertEqual(unfrozen(self.project("meadow@v1", None), self.store), [])
        self.assertEqual(
            [str(problem) for problem in unfrozen(self.project("meadow@v2"), self.store)],
            [f"{self.store}/meadow/v2: is missing, so meadow@v2 is not frozen"],
        )

    def test_environments_are_loaded_by_their_version(self) -> None:
        self.assertEqual(worlds(self.project("meadow@v1"), self.store), {"meadow@v1": self.world})


class NameTest(SurroundTest):
    def test_the_files_of_a_version_have_a_folder_of_their_own(self) -> None:
        self.assertEqual(clip_key("meadow@v1", "brook"), "meadow@v1.brook")
        self.assertEqual(clip_folder(self.world, "brook"), f"{FOLDER}/clips/brook")
        tree = self.world.models["tree"]
        self.assertEqual(published(self.world, tree), f"{FOLDER}/models/tree.glb")

    def test_every_model_picture_and_frame_is_published(self) -> None:
        self.assertEqual(
            files(self.world, self.clips),
            {
                f"{FOLDER}/models/tree.glb": self.world.models["tree"],
                f"{FOLDER}/pictures/grass.png": self.world.pictures["grass"],
                f"{FOLDER}/pictures/sky.svg": self.world.pictures["sky"],
                f"{FOLDER}/pictures/sign.svg": self.world.pictures["sign"],
                f"{FOLDER}/clips/brook/1.webp": Path("brook/1.webp"),
                f"{FOLDER}/clips/brook/2.webp": Path("brook/2.webp"),
                f"{FOLDER}/clips/mill/1.webp": Path("mill/1.webp"),
                f"{FOLDER}/clips/mill/2.webp": Path("mill/2.webp"),
                f"{FOLDER}/clips/mill/3.webp": Path("mill/3.webp"),
            },
        )


class SunTest(unittest.TestCase):
    def test_the_sun_stands_where_the_light_says(self) -> None:
        light = Light.model_validate(definition()["light"])
        half = round(math.sqrt(0.5), 6)
        for side, height, way in (
            (0, 45, [0, half, half]),
            (90, 45, [half, half, 0]),
            (-90, 45, [-half, half, 0]),
            (180, 45, [0, half, -half]),
            (30, 90, [0, 1, 0]),
            (-150, 90, [0, 1, 0]),
            (90, 30, [0.866025, 0.5, 0]),
        ):
            with self.subTest(side=side, height=height):
                found = sunward(light.model_copy(update={"side": side, "height": height}))
                self.assertEqual(found, way)
                self.assertNotIn("-0.0", json.dumps(found))


class SurroundingsTest(SurroundTest):
    def surroundings(self) -> Any:
        return json.loads(json.dumps(surroundings(self.world, self.clips, TIMED)))

    def test_the_browser_gets_the_ground_the_wall_and_the_light(self) -> None:
        found = self.surroundings()
        things = found.pop("things")
        self.assertEqual(len(things), 4)
        self.assertEqual(
            found,
            {
                "ref": "meadow@v1",
                "edges": {"left": 9, "right": 8, "back": 7, "front": 3, "top": 5},
                "ground": {
                    "colour": "#80b070",
                    "picture": f"{FOLDER}/pictures/grass.png",
                    "tile": 2,
                },
                "backdrop": {"colour": "#a0d0f0", "picture": f"{FOLDER}/pictures/sky.svg"},
                "light": {
                    "sunward": [0.353553, 0.707107, 0.612372],
                    "colour": "#fff0d0",
                    "strength": 2,
                    "sky": "#ffffff",
                    "bounce": "#d0e0b0",
                    "fill": 1.5,
                    "shadow": 0.25,
                },
            },
        )

    def test_every_thing_has_its_place_and_what_it_shows(self) -> None:
        self.assertEqual(
            self.surroundings()["things"],
            [
                {
                    "at": [-1, 0, -3],
                    "height": 2.5,
                    "turn": 40,
                    "model": f"{FOLDER}/models/tree.glb",
                },
                {
                    "at": [2, 0.75, -1],
                    "height": 0.5,
                    "turn": 0,
                    "picture": f"{FOLDER}/pictures/sign.svg",
                },
                {
                    "at": [0, 0, 1],
                    "height": 1,
                    "turn": 0,
                    "clip": {
                        "folder": f"{FOLDER}/clips/brook",
                        "frames": [[100, 1], [101, 2], [102, 1], [103, 2], [104, 1]],
                    },
                },
                {
                    "at": [3, 0, -4],
                    "height": 2,
                    "turn": 0,
                    "clip": {
                        "folder": f"{FOLDER}/clips/mill",
                        "frames": [[100, 1], [101, 2], [102, 3]],
                    },
                },
            ],
        )

    def test_an_environment_without_pictures_shows_colours(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            plain = definition(
                ground={"colour": "#80b070"}, backdrop={"colour": "#a0d0f0"}, things={}
            )
            found = surroundings(frozen_world(Path(name), "plain", plain), {}, TIMED)
        self.assertEqual(found["ground"], {"colour": "#80b070", "picture": None, "tile": None})
        self.assertEqual(found["backdrop"], {"colour": "#a0d0f0", "picture": None})
        self.assertEqual(found["things"], [])
