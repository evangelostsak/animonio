import tempfile
import unittest
from pathlib import Path

from animonio.character import images
from animonio.character.errors import CharacterError
from animonio.character.figure.files import NO_RELEASE
from animonio.environment.definition import Thing
from animonio.environment.load import (
    NOT_AN_ID,
    NOT_FRAMES,
    Footage,
    World,
    footage,
    frames,
    load_world,
    only,
    open_world,
)
from tests.unit.character.figure.glbs import glb
from tests.unit.environment.worlds import DRAWN, Data, definition, model, write_world, write_yaml


class WorldTest(unittest.TestCase):
    store: Path
    directory: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.store = Path(workspace.name)
        self.directory = write_world(self.store, "meadow")

    def write(self, document: Data) -> None:
        write_yaml(self.directory / "environment.yml", document)

    def problems(self) -> list[str]:
        """Returns every problem of the environment, its path without the store."""
        try:
            load_world(self.store, "meadow")
        except CharacterError as error:
            return [
                f"{found.path.relative_to(self.directory).as_posix()}: {found.problem}"
                for found in error.problems
            ]
        return []


class OpenTest(WorldTest):
    def test_an_environment_is_opened_with_every_file_it_shows(self) -> None:
        world = load_world(self.store, "meadow")
        here = self.directory
        mill = here / "clips" / "mill"
        self.assertEqual(
            world,
            World(
                "meadow",
                here,
                world.definition,
                {"tree": here / "models" / "tree.glb"},
                {
                    "grass": here / "pictures" / "grass.png",
                    "sky": here / "pictures" / "sky.svg",
                    "sign": here / "pictures" / "sign.svg",
                },
                {
                    "brook": Footage(
                        here / "clips" / "brook.mp4",
                        (here / "clips" / "brook.mp4",),
                        here / "clips" / "brook.yml",
                        None,
                    ),
                    "mill": Footage(
                        mill / "mill-%d.png",
                        tuple(mill / f"mill-{number}.png" for number in (1, 2, 3)),
                        mill / "made.yml",
                        12,
                    ),
                },
            ),
        )
        self.assertEqual(world.definition.name, "Meadow")

    def test_the_files_of_an_environment_hold_what_it_shows_and_what_made_it(self) -> None:
        (self.directory / "pictures" / "spare.svg").write_bytes(b"spare")
        world = load_world(self.store, "meadow")
        self.assertEqual(
            [path.relative_to(self.directory).as_posix() for path in world.files],
            [
                "environment.yml",
                "models/tree.glb",
                "pictures/grass.png",
                "pictures/sky.svg",
                "pictures/sign.svg",
                "clips/brook.mp4",
                "clips/mill/mill-1.png",
                "clips/mill/mill-2.png",
                "clips/mill/mill-3.png",
                "pictures/grass.yml",
                "pictures/sky.yml",
                "pictures/sign.yml",
                "clips/brook.yml",
                "clips/mill/made.yml",
            ],
        )

    def test_opening_leaves_out_files_that_are_not_there(self) -> None:
        (self.directory / "pictures" / "sky.svg").unlink()
        (self.directory / "clips" / "brook.mp4").unlink()
        world = open_world(self.directory, "meadow")
        self.assertEqual(list(world.pictures), ["grass", "sign"])
        self.assertEqual(list(world.clips), ["mill"])

    def test_an_environment_without_things_needs_no_script(self) -> None:
        (self.directory / "models" / "build.py").unlink()
        self.assertEqual(self.problems(), ["models/build.py: is missing"])
        self.write(definition(things={}))
        self.assertEqual(self.problems(), [])

    def test_an_id_that_leaves_the_store_is_refused(self) -> None:
        for environment_id in ("../meadow", "Meadow", "meadow\n", ""):
            with (
                self.subTest(environment_id=environment_id),
                self.assertRaises(CharacterError) as raised,
            ):
                load_world(self.store, environment_id)
            self.assertEqual(str(raised.exception), f"{self.store / environment_id}: {NOT_AN_ID}")


class NamesTest(WorldTest):
    def test_a_name_is_neither_a_direction_nor_used_twice(self) -> None:
        document = definition()
        spot = {"across": 0, "depth": 0}
        oak = document["things"]["oak"]
        document["places"] |= {"left": spot, "viewer": spot, "oak": spot}
        document["things"] |= {"right": oak}
        self.write(document)
        self.assertEqual(
            self.problems(),
            [
                "environment.yml: places.left: is the name of a direction",
                "environment.yml: places.viewer: is the name of a direction",
                "environment.yml: things.right: is the name of a direction",
                "environment.yml: things.oak: is also the name of a place",
            ],
        )


class EdgesTest(WorldTest):
    def test_places_and_things_stand_within_the_edges(self) -> None:
        document = definition()
        document["places"] = {
            "a": {"across": -9, "depth": -3},
            "b": {"across": 8, "depth": 7},
            "c": {"across": -9.1, "depth": 0},
            "d": {"across": 8.1, "depth": 0},
            "e": {"across": 0, "depth": -3.1},
            "f": {"across": 0, "depth": 7.1},
        }
        document["things"]["oak"]["across"] = 20
        self.write(document)
        beyond = "lies beyond the edges of the environment"
        self.assertEqual(
            self.problems(),
            [
                f"environment.yml: places.c: (-9.1, 0) {beyond}",
                f"environment.yml: places.d: (8.1, 0) {beyond}",
                f"environment.yml: places.e: (0, -3.1) {beyond}",
                f"environment.yml: places.f: (0, 7.1) {beyond}",
                f"environment.yml: things.oak: (20, 3) {beyond}",
            ],
        )


class PictureTest(WorldTest):
    def test_a_picture_is_there_exactly_once(self) -> None:
        pictures = self.directory / "pictures"
        self.assertEqual(only(pictures, "sky", (".svg", ".png")), (pictures / "sky.svg", ""))
        (pictures / "grass.webp").write_bytes(b"")
        (pictures / "sky.svg").unlink()
        (pictures / "sign.svg").unlink()
        self.assertEqual(
            self.problems(),
            [
                (
                    "environment.yml: ground.picture: pictures/ holds more than one of grass.svg, "
                    "grass.png, grass.webp"
                ),
                (
                    "environment.yml: backdrop.picture: pictures/ holds none of sky.svg, sky.png, "
                    "sky.webp"
                ),
                (
                    "environment.yml: things.sign.picture: pictures/ holds none of sign.svg, "
                    "sign.png, sign.webp"
                ),
            ],
        )

    def test_a_picture_that_cannot_be_read_is_reported(self) -> None:
        path = self.directory / "pictures" / "grass.png"
        path.write_bytes(b"no picture")
        problems = self.problems()
        self.assertEqual(len(problems), 1)
        with self.assertRaises(images.ImageError) as raised:
            images.read(path, "png")
        self.assertEqual(problems[0], f"pictures/grass.png: {raised.exception}")


class ModelTest(WorldTest):
    def test_a_missing_model_is_reported(self) -> None:
        (self.directory / "models" / "tree.glb").unlink()
        self.assertEqual(
            self.problems(), ["models/tree.glb: cannot be read: No such file or directory"]
        )

    def test_every_problem_of_a_model_is_reported(self) -> None:
        document = model(extras={"shading": "shiny"}) | {"scenes": []}
        (self.directory / "models" / "tree.glb").write_bytes(glb(document, b""))
        problems = self.problems()
        self.assertEqual(len(problems), 2)
        self.assertIn("models/tree.glb: object crown has the shading 'shiny'", problems[0])
        self.assertEqual(problems[1], f"models/tree.glb: {NO_RELEASE}")


class RecordTest(WorldTest):
    def test_every_picture_and_clip_says_what_made_it(self) -> None:
        (self.directory / "pictures" / "sky.yml").unlink()
        write_yaml(self.directory / "clips" / "brook.yml", {"drawn": ""})
        (self.directory / "clips" / "mill" / "made.yml").unlink()
        missing = "is missing: it says what made the picture or clip next to it"
        self.assertEqual(
            self.problems(),
            [
                f"pictures/sky.yml: {missing}",
                "clips/brook.yml: drawn: must not be blank",
                f"clips/mill/made.yml: {missing}",
            ],
        )


class ClipTest(WorldTest):
    def test_a_clip_is_there_exactly_once(self) -> None:
        clips = self.directory / "clips"
        (clips / "brook.webm").write_bytes(b"")
        self.assertEqual(
            self.problems(),
            [
                (
                    "environment.yml: things.brook.clip: clips/ holds more than one of brook.mp4, "
                    "brook.mov, brook.mkv, brook.webm"
                )
            ],
        )

    def test_only_a_folder_of_frames_has_a_rate(self) -> None:
        document = definition()
        document["things"]["brook"]["fps"] = 12
        del document["things"]["mill"]["fps"]
        self.write(document)
        self.assertEqual(
            self.problems(),
            [
                (
                    "environment.yml: things.brook.fps: is only for a folder of frames, and "
                    "brook.mp4 is a video"
                ),
                "environment.yml: things.mill.fps: is required, as clips/mill/ holds frames",
            ],
        )

    def test_a_clip_may_be_a_single_frame_with_a_name_of_its_own(self) -> None:
        folder = self.directory / "clips" / "camp"
        folder.mkdir()
        (folder / "camp-fire-1.webp").write_bytes(b"")
        clip = Thing.model_validate(
            {"clip": "camp", "across": 0, "depth": 0, "height": 1, "fps": 5}
        )
        frame = folder / "camp-fire-1.webp"
        self.assertEqual(
            footage(folder.parent, clip, "camp"),
            (Footage(folder / "camp-fire-%d.webp", (frame,), folder / "made.yml", 5), None),
        )

    def test_a_folder_that_holds_no_frames_is_reported(self) -> None:
        (self.directory / "clips" / "mill" / "mill-2.png").unlink()
        self.assertEqual(
            self.problems(), [f"environment.yml: things.mill.clip: clips/mill/ {NOT_FRAMES}"]
        )

    def test_things_that_show_one_clip_agree_on_its_rate(self) -> None:
        document = definition()
        mill = document["things"]["mill"]
        document["things"] |= {"second": mill, "third": mill | {"fps": 24}}
        self.write(document)
        self.assertEqual(
            self.problems(),
            ["environment.yml: things.third.fps: another thing shows mill at 12 frames per second"],
        )


class FramesTest(unittest.TestCase):
    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.folder = Path(workspace.name)

    def fill(self, *names: str) -> None:
        for name in names:
            (self.folder / name).write_bytes(b"")

    def test_frames_are_in_the_order_of_their_numbers(self) -> None:
        self.fill(*(f"take-one-{number}.webp" for number in range(1, 12)))
        write_yaml(self.folder / "made.yml", DRAWN)
        self.assertEqual(
            frames(self.folder),
            tuple(self.folder / f"take-one-{number}.webp" for number in range(1, 12)),
        )

    def test_a_folder_with_anything_else_holds_no_frames(self) -> None:
        for names in (
            (),
            ("a-1.png", "notes.txt"),
            ("a-1.png", "b-2.png"),
            ("a-1.png", "a-2.webp"),
            ("a-2.png", "a-3.png"),
            ("a-1.png", "a-3.png"),
            ("a-0.png", "a-1.png"),
            ("a-1.jpg",),
        ):
            with self.subTest(names=names), tempfile.TemporaryDirectory() as name:
                self.folder = Path(name)
                self.fill(*names)
                self.assertEqual(frames(self.folder), ())
