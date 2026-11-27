import tempfile
import unittest
import zipfile
from pathlib import Path

import yaml
from PIL import Image

from animonio.character.errors import CharacterError, file_problem
from animonio.character.load import NOT_AN_ID
from animonio.generation.puppet.rig import (
    Rigged,
    archive,
    grown,
    move_into,
    rig,
    square,
    within,
)
from animonio.spec.character import Anchors, Definition, Point
from animonio.spec.generation import Box
from tests.unit.generation.puppet.puppets import puppet
from tests.unit.generation.puppet.rigging import PARTS, VOICE, FakeRigger, layered, write_brief

ORIGINALS = ["eye_l", "eye_r", "face_base", "hair_front", "mouth", "torso"]
SPLIT = [
    "00_torso.png",
    "01_face_base.png",
    "02_eye_l.png",
    "03_eye_r.png",
    "04_mouth.png",
    "05_hair_front.png",
    "90_eye_closed_l.png",
    "91_mouth_cavity.png",
]
LAYERS = [
    "body.png",
    "eyes-closed.png",
    "eyes-open.png",
    "head.png",
    *(f"mouth/{shape}.png" for shape in "abcdefghx"),
]


def pixel(path: Path, at: tuple[int, int]) -> tuple[int, ...]:
    with Image.open(path) as image:
        found: tuple[int, ...] = image.convert("RGBA").getpixel(at)  # type: ignore[assignment]
        return found


class RigTest(unittest.TestCase):
    store: Path
    directory: Path
    rigger: FakeRigger

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.store = Path(workspace.name)
        self.directory = write_brief(self.store, "mia")
        layered(self.directory / "mia.psd", (64, 96), PARTS)
        self.rigger = FakeRigger()

    def rigged(self, *, cubism: bool = False) -> Rigged:
        return rig(self.store, "mia", cubism=cubism, rigger=self.rigger.tools())

    def failure(self) -> list[str]:
        with self.assertRaises(CharacterError) as raised:
            self.rigged()
        return [
            str(problem).removeprefix(f"{self.directory}/") for problem in raised.exception.problems
        ]


class PuppetTest(RigTest):
    def test_a_puppet_is_rigged_from_the_layers_of_its_psd_on_a_square_canvas(self) -> None:
        self.assertEqual(self.rigged(), Rigged(self.directory, 96, ()))
        self.assertEqual(
            [(name, live2d) for _, name, live2d in self.rigger.converted], [("model", False)]
        )
        split = self.directory / "split"
        self.assertEqual(sorted(path.name for path in split.iterdir()), SPLIT)
        with Image.open(split / "00_torso.png") as torso:
            self.assertEqual(torso.size, (96, 96))
            self.assertEqual(torso.getchannel("A").getbbox(), (36, 50, 60, 90))
        self.assertEqual((self.directory / "puppet" / "model.inp").read_bytes(), puppet())
        self.assertEqual(
            sorted(path.name for path in (self.directory / "puppet").iterdir()), ["model.inp"]
        )

    def test_the_definition_records_the_brief_the_canvas_and_the_anchors(self) -> None:
        self.rigged()
        written = yaml.safe_load((self.directory / "character.yml").read_text(encoding="utf-8"))
        self.assertEqual(
            Definition.model_validate(written),
            Definition.model_validate(
                {
                    "name": "Mia",
                    "kind": "puppet",
                    "input": {"layers": "mia.psd"},
                    "voice": VOICE,
                    "canvas": {"width": 96, "height": 96},
                    "layer_format": "png",
                    "anchors": Anchors(
                        head_pivot=Point(x=48, y=49),
                        eyes=Point(x=48, y=23),
                        mouth=Point(x=48, y=36),
                    ).model_dump(),
                }
            ),
        )

    def test_the_notes_of_the_brief_are_kept_in_the_input(self) -> None:
        write_brief(self.store, "mia", text="A fox who sings")
        self.rigged()
        written = yaml.safe_load((self.directory / "character.yml").read_text(encoding="utf-8"))
        self.assertEqual(written["input"], {"layers": "mia.psd", "text": "A fox who sings"})

    def test_a_head_pivot_below_the_canvas_stays_on_it(self) -> None:
        parts = PARTS | {"mouth": ((28, 80, 36, 94), "#cc3333")}
        layered(self.directory / "mia.psd", (64, 96), parts)
        self.rigged()
        written = yaml.safe_load((self.directory / "character.yml").read_text(encoding="utf-8"))
        self.assertEqual(written["anchors"]["head_pivot"], {"x": 48.0, "y": 96.0})

    def test_wide_layers_stand_at_the_bottom_of_the_square(self) -> None:
        layered(self.directory / "mia.psd", (96, 64), PARTS)
        self.assertEqual(self.rigged().side, 96)
        with Image.open(self.directory / "split" / "00_torso.png") as torso:
            self.assertEqual(torso.getchannel("A").getbbox(), (20, 82, 44, 96))


class ContractTest(RigTest):
    def test_every_layer_of_the_contract_is_written(self) -> None:
        self.rigged()
        layers = self.directory / "layers"
        found = sorted(path.relative_to(layers).as_posix() for path in layers.rglob("*.png"))
        self.assertEqual(found, LAYERS)

    def test_the_body_is_the_psd_at_rest_without_the_parts_image2live2d_adds(self) -> None:
        self.rigged()
        body = self.directory / "layers" / "body.png"
        self.assertEqual(pixel(body, (48, 36)), (204, 51, 51, 255))
        self.assertEqual(pixel(body, (40, 22)), (34, 34, 34, 255))
        self.assertEqual(pixel(body, (2, 2)), (0, 0, 0, 0))
        self.assertEqual(pixel(self.directory / "layers" / "head.png", (48, 36)), (0, 0, 0, 0))

    def test_eye_and_mouth_layers_cover_their_regions_grown_by_their_height(self) -> None:
        self.rigged()
        layers = self.directory / "layers"
        self.assertEqual(pixel(layers / "eyes-open.png", (40, 22)), (34, 34, 34, 255))
        self.assertEqual(pixel(layers / "eyes-open.png", (48, 36)), (0, 0, 0, 0))
        self.assertEqual(pixel(layers / "eyes-closed.png", (32, 14)), (10, 100, 0, 255))
        self.assertEqual(pixel(layers / "eyes-closed.png", (31, 14)), (0, 0, 0, 0))
        self.assertEqual(pixel(layers / "eyes-closed.png", (63, 31)), (10, 100, 0, 255))
        self.assertEqual(pixel(layers / "eyes-closed.png", (64, 31)), (0, 0, 0, 0))
        self.assertEqual(pixel(layers / "mouth/d.png", (40, 30)), (210, 130, 200, 255))
        self.assertEqual(pixel(layers / "mouth/d.png", (40, 29)), (0, 0, 0, 0))
        self.assertEqual(pixel(layers / "mouth/f.png", (55, 41)), (60, 0, 200, 255))
        self.assertEqual(pixel(layers / "mouth/f.png", (56, 41)), (0, 0, 0, 0))

    def test_poses_swap_in_closed_eyes_and_show_the_inside_of_an_open_mouth(self) -> None:
        self.rigged()
        closed = sorted({*ORIGINALS, "eye_closed_l"} - {"eye_l", "eye_r"})
        rendered = self.rigger.rendered
        self.assertEqual(rendered[0], (closed, {"ParamEyeLOpen": 0.0, "ParamEyeROpen": 0.0}, 96))
        mouths = [(roles, settings) for roles, settings, _ in rendered[1:]]
        opened = sorted([*ORIGINALS, "mouth_cavity"])
        self.assertEqual(
            mouths,
            [
                (ORIGINALS, {"ParamMouthOpenY": 0.0, "ParamMouthForm": 0.0}),
                (opened, {"ParamMouthOpenY": 0.2, "ParamMouthForm": 0.0}),
                (opened, {"ParamMouthOpenY": 0.5, "ParamMouthForm": 0.2}),
                (opened, {"ParamMouthOpenY": 1.0, "ParamMouthForm": 0.3}),
                (opened, {"ParamMouthOpenY": 0.5, "ParamMouthForm": -0.4}),
                (opened, {"ParamMouthOpenY": 0.25, "ParamMouthForm": -1.0}),
                (opened, {"ParamMouthOpenY": 0.1, "ParamMouthForm": 0.4}),
                (opened, {"ParamMouthOpenY": 0.4, "ParamMouthForm": 0.2}),
                (ORIGINALS, {"ParamMouthOpenY": 0.0, "ParamMouthForm": 0.0}),
            ],
        )


class Live2DTest(RigTest):
    def test_with_cubism_the_live2d_model_is_archived_beside_the_puppet(self) -> None:
        self.rigged(cubism=True)
        self.assertEqual([live2d for _, _, live2d in self.rigger.converted], [True])
        path = self.directory / "puppet" / "live2d.zip"
        with zipfile.ZipFile(path) as bundle:
            entries = bundle.infolist()
        self.assertEqual(
            [entry.filename for entry in entries], ["model.model3.json", "textures/000_tex.png"]
        )
        self.assertEqual({entry.date_time for entry in entries}, {(1980, 1, 1, 0, 0, 0)})
        self.assertEqual({entry.external_attr >> 16 for entry in entries}, {0o644})
        self.assertEqual({entry.compress_type for entry in entries}, {zipfile.ZIP_DEFLATED})
        first = path.read_bytes()
        self.rigged(cubism=True)
        self.assertEqual(path.read_bytes(), first)

    def test_a_new_rig_replaces_every_file_of_the_last_one(self) -> None:
        self.rigged(cubism=True)
        (self.directory / "split" / "stale.png").write_bytes(b"old")
        self.rigged()
        self.assertFalse((self.directory / "puppet" / "live2d.zip").exists())
        self.assertFalse((self.directory / "split" / "stale.png").exists())


class ProblemTest(RigTest):
    def test_the_warnings_of_image2live2d_are_passed_on(self) -> None:
        self.rigger.reasons.append("lint:mesh_too_coarse")
        self.assertEqual(self.rigged().warnings, ("lint:mesh_too_coarse",))

    def test_a_missing_brief_is_reported(self) -> None:
        (self.directory / "puppet.yml").unlink()
        self.assertEqual(self.failure(), ["puppet.yml: cannot be read: No such file or directory"])

    def test_a_missing_psd_names_its_place(self) -> None:
        (self.directory / "mia.psd").unlink()
        self.assertEqual(
            self.failure(),
            ["mia.psd: is missing; save the character's layers there as a layered PSD"],
        )

    def test_a_file_that_is_no_psd_is_refused(self) -> None:
        (self.directory / "mia.psd").write_bytes(b"not a psd")
        failure = self.failure()
        self.assertEqual(len(failure), 1)
        self.assertTrue(failure[0].startswith("mia.psd: is not a layered PSD: "))

    def test_layers_without_eyes_or_mouth_say_how_to_name_them(self) -> None:
        parts = {name: part for name, part in PARTS.items() if name in {"body", "face"}}
        layered(self.directory / "mia.psd", (64, 96), parts)
        self.assertEqual(
            self.failure(),
            [
                (
                    "mia.psd: has no layer of the eyes; name every eye layer with the word eye, "
                    "such as left eye"
                ),
                "mia.psd: has no layer of the mouth; name it with the word mouth",
            ],
        )
        self.assertFalse((self.directory / "puppet").exists())

    def test_an_empty_eye_layer_is_no_eye(self) -> None:
        parts = PARTS | {
            "left eye": ((0, 0, 0, 0), "#222222"),
            "right eye": ((0, 0, 0, 0), "#222222"),
        }
        layered(self.directory / "mia.psd", (64, 96), parts)
        self.assertEqual(len(self.failure()), 1)

    def test_an_id_that_is_no_id_is_refused(self) -> None:
        with self.assertRaises(CharacterError) as raised:
            rig(self.store, "Mia", cubism=False, rigger=self.rigger.tools())
        self.assertEqual(raised.exception.problems, [file_problem(self.store / "Mia", NOT_AN_ID)])


class HelperTest(unittest.TestCase):
    def test_a_square_centres_its_image_across_and_stands_it_at_the_bottom(self) -> None:
        image = Image.new("RGBA", (3, 2), "#ff0000")
        placed = square(image, 6)
        self.assertEqual((placed.size, placed.getchannel("A").getbbox()), ((6, 6), (1, 4, 4, 6)))

    def test_a_region_grows_by_its_height_within_the_canvas(self) -> None:
        self.assertEqual(grown(Box(left=1, top=2, right=10, bottom=5), 12), (0, 0, 12, 8))
        self.assertEqual(grown(Box(left=5, top=6, right=7, bottom=7), 20), (4, 5, 8, 8))

    def test_within_keeps_the_region_and_clears_the_rest(self) -> None:
        image = Image.new("RGBA", (4, 4), (10, 20, 30, 255))
        image.putpixel((2, 2), (5, 5, 5, 0))
        kept = within(image, (1, 1, 3, 3))
        self.assertEqual(kept.getpixel((1, 1)), (10, 20, 30, 255))
        self.assertEqual(kept.getpixel((0, 0)), (0, 0, 0, 0))
        self.assertEqual(kept.getpixel((2, 2)), (0, 0, 0, 0))

    def test_an_archive_lists_its_files_in_order_with_fixed_times(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            source = Path(scratch) / "bundle"
            (source / "b").mkdir(parents=True)
            (source / "b" / "z.json").write_text("{}", encoding="utf-8")
            (source / "a.json").write_text("[]", encoding="utf-8")
            target = Path(scratch) / "bundle.zip"
            archive(source, target)
            with zipfile.ZipFile(target) as bundle:
                self.assertEqual(bundle.namelist(), ["a.json", "b/z.json"])
                self.assertEqual(bundle.read("b/z.json"), b"{}")

    def test_moving_into_a_place_replaces_what_was_there(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            source, target = Path(scratch) / "new", Path(scratch) / "old"
            source.mkdir()
            (source / "kept").write_text("new", encoding="utf-8")
            target.mkdir()
            (target / "gone").write_text("old", encoding="utf-8")
            move_into(source, target)
            self.assertEqual(sorted(path.name for path in target.iterdir()), ["kept"])
            move_into(target, Path(scratch) / "fresh")
            self.assertTrue((Path(scratch) / "fresh" / "kept").is_file())
