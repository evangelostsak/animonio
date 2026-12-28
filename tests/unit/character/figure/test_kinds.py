import tempfile
import unittest
from pathlib import Path

from animonio.character.errors import CharacterError, file_problem
from animonio.character.figure.files import Figure, load_figure
from animonio.character.figure.kinds import is_figure, load_any
from animonio.character.load import NOT_AN_ID, load
from tests.unit.character.figure.glbs import write_figure
from tests.unit.character.samples.drawings import EVERY_LAYER, definition, write_character


class KindsTest(unittest.TestCase):
    store: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.store = Path(workspace.name)

    def failure(self, character_id: str) -> CharacterError:
        with self.assertRaises(CharacterError) as raised:
            load_any(self.store, character_id)
        return raised.exception


class IsFigureTest(KindsTest):
    def test_only_a_definition_of_kind_3d_is_a_figure(self) -> None:
        for name, text, found in (
            ("doll", "kind: 3d\n", True),
            ("max", "kind: recipe\n", False),
            ("bare", "name: Bare\n", False),
            ("list", "- kind\n", False),
        ):
            with self.subTest(name=name):
                directory = self.store / name
                directory.mkdir()
                (directory / "character.yml").write_text(text, encoding="utf-8")
                self.assertIs(is_figure(directory), found)

    def test_an_unreadable_definition_is_reported_with_its_path(self) -> None:
        path = self.store / "max" / "character.yml"
        self.assertEqual(
            self.failure("max").problems,
            [file_problem(path, "cannot be read: No such file or directory")],
        )


class LoadAnyTest(KindsTest):
    def test_a_3d_character_and_a_layered_one_are_each_loaded_as_their_kind(self) -> None:
        directory = write_figure(self.store, "doll")
        write_character(self.store, "max", definition(), EVERY_LAYER)
        self.assertEqual(load_any(self.store, "doll"), load_figure(directory, "doll"))
        self.assertEqual(load_any(self.store, "max"), load(self.store, "max"))
        self.assertIsInstance(load_any(self.store, "doll"), Figure)

    def test_a_companion_is_loaded_from_the_folder_of_the_companions(self) -> None:
        directory = write_figure(self.store, "companions/rex")
        self.assertEqual(
            load_any(self.store, "companions/rex"), load_figure(directory, "companions/rex")
        )

    def test_an_id_that_is_not_an_id_is_refused_before_any_path_is_read(self) -> None:
        write_figure(self.store, "doll")
        for character_id in ("Doll", "../doll", "doll/v1", "doll\n", ""):
            with self.subTest(character_id=character_id):
                self.assertEqual(
                    self.failure(character_id).problems,
                    [file_problem(self.store / character_id, NOT_AN_ID)],
                )
