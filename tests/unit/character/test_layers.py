import tempfile
import unittest
from pathlib import Path

from animonio.character.errors import file_problem
from animonio.character.layers import EXTENDED_MOUTHS, REQUIRED, UNKNOWN, find, is_layer
from tests.unit.character.samples.drawings import EVERY_LAYER


class ContractTest(unittest.TestCase):
    def test_the_contract_requires_body_head_both_eye_states_and_mouths_a_to_f(self) -> None:
        self.assertEqual(
            REQUIRED,
            ("body", "head", "eyes-open", "eyes-closed", *(f"mouth/{shape}" for shape in "abcdef")),
        )
        self.assertEqual(EXTENDED_MOUTHS, ("mouth/g", "mouth/h", "mouth/x"))

    def test_poses_and_brows_take_any_id(self) -> None:
        for name in ("poses/wave", "poses/point-left", "brows/raised", "brows/2"):
            with self.subTest(name=name):
                self.assertTrue(is_layer(name))

    def test_other_names_are_no_layers(self) -> None:
        for name in ("mouth/i", "mouth", "eyes", "poses", "poses/Wave", "poses/a--b", "arms/wave"):
            with self.subTest(name=name):
                self.assertFalse(is_layer(name))
        self.assertFalse(is_layer("x/poses/wave"))
        self.assertFalse(is_layer("poses/wave/up"))


class FindTest(unittest.TestCase):
    directory: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)

    def layer(self, relative: str) -> Path:
        path = self.directory / "layers" / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
        return path

    def test_every_layer_is_found_by_name(self) -> None:
        paths = {name: self.layer(f"{name}.png") for name in EVERY_LAYER}
        found, problems = find(self.directory, "png")
        self.assertEqual(problems, [])
        self.assertEqual(found, paths)
        self.assertEqual(list(found), sorted(found, key=lambda name: f"{name}.png"))

    def test_every_missing_required_layer_is_named_with_its_path(self) -> None:
        self.layer("mouth/b.svg")
        found, problems = find(self.directory, "svg")
        self.assertEqual(list(found), ["mouth/b"])
        self.assertEqual(
            problems,
            [
                file_problem(self.directory / "layers" / f"{name}.svg", "is missing")
                for name in REQUIRED
                if name != "mouth/b"
            ],
        )

    def test_a_character_without_a_layers_directory_misses_every_layer(self) -> None:
        found, problems = find(self.directory, "webp")
        self.assertEqual(found, {})
        self.assertEqual(len(problems), len(REQUIRED))

    def test_unknown_files_and_files_of_another_format_are_reported(self) -> None:
        for name in REQUIRED:
            self.layer(f"{name}.svg")
        unknown = self.layer("mouth/q.svg")
        other = self.layer("poses/wave.png")
        self.layer("brows/raised.svg")
        found, problems = find(self.directory, "svg")
        self.assertEqual(
            problems,
            [
                file_problem(unknown, UNKNOWN),
                file_problem(other, "is not a .svg file like every layer"),
            ],
        )
        self.assertEqual(len(found), len(REQUIRED) + 1)

    def test_directories_inside_layers_are_not_files(self) -> None:
        for name in REQUIRED:
            self.layer(f"{name}.svg")
        (self.directory / "layers" / "poses" / "empty").mkdir(parents=True)
        self.assertEqual(find(self.directory, "svg")[1], [])
