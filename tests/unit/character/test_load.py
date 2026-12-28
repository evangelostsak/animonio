import tempfile
import unittest
from pathlib import Path

from animonio.character.errors import CharacterError, FileProblem, file_problem
from animonio.character.load import (
    NOT_AN_ID,
    Character,
    anchor_problems,
    definition,
    image_problems,
    load,
)
from animonio.character.load import (
    document as read_document,
)
from animonio.spec.character import Definition, Point
from animonio.spec.problems import Problem
from tests.unit.character.samples.drawings import (
    EVERY_LAYER,
    HEIGHT,
    WIDTH,
    png,
    svg,
    webp_lossy,
    write_character,
)
from tests.unit.character.samples.drawings import definition as document
from tests.unit.generation.puppet.puppets import puppet, write_puppet


def messages(error: CharacterError, store: Path) -> list[str]:
    return [str(problem).removeprefix(f"{store}/") for problem in error.problems]


class CharacterTest(unittest.TestCase):
    store: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.store = Path(workspace.name)

    def failure(self, character_id: str) -> list[str]:
        with self.assertRaises(CharacterError) as raised:
            load(self.store, character_id)
        return messages(raised.exception, self.store)


class DefinitionTest(CharacterTest):
    def test_a_valid_definition_is_returned(self) -> None:
        directory = write_character(self.store, "max", document(), [])
        self.assertEqual(
            definition(directory / "character.yml"), Definition.model_validate(document())
        )

    def test_an_unreadable_definition_is_reported_with_its_path(self) -> None:
        path = self.store / "max" / "character.yml"
        with self.assertRaises(CharacterError) as raised:
            definition(path)
        self.assertEqual(
            raised.exception.problems,
            [file_problem(path, "cannot be read: No such file or directory")],
        )

    def test_definition_problems_are_reported_with_the_path_and_field(self) -> None:
        directory = write_character(self.store, "max", document(anchors={}, kind="drawn"), [])
        path = directory / "character.yml"
        with self.assertRaises(CharacterError) as raised:
            definition(path)
        self.assertEqual(
            raised.exception.problems,
            [
                FileProblem(
                    path,
                    Problem(
                        "kind", "Input should be 'recipe', 'generated', 'puppet' or 'portrait'"
                    ),
                ),
                FileProblem(path, Problem("anchors.head_pivot", "is required")),
                FileProblem(path, Problem("anchors.eyes", "is required")),
                FileProblem(path, Problem("anchors.mouth", "is required")),
            ],
        )


class DocumentTest(CharacterTest):
    def test_any_model_is_read_from_yaml_or_json(self) -> None:
        path = self.store / "point.json"
        path.write_text('{"x": 1, "y": 2.5}', encoding="utf-8")
        self.assertEqual(read_document(path, Point), Point(x=1, y=2.5))

    def test_problems_name_the_field_of_the_model(self) -> None:
        path = self.store / "point.json"
        path.write_text("{}", encoding="utf-8")
        with self.assertRaises(CharacterError) as raised:
            read_document(path, Point)
        self.assertEqual(
            raised.exception.problems,
            [FileProblem(path, Problem(field, "is required")) for field in ("x", "y")],
        )


class AnchorProblemsTest(unittest.TestCase):
    def test_anchors_on_or_inside_the_canvas_edges_are_fine(self) -> None:
        anchors = {
            "head_pivot": {"x": 0, "y": 0},
            "eyes": {"x": WIDTH, "y": HEIGHT},
            "mouth": {"x": 0.5, "y": HEIGHT},
        }
        self.assertEqual(anchor_problems(Definition.model_validate(document(anchors=anchors))), [])

    def test_every_anchor_outside_the_canvas_is_reported(self) -> None:
        anchors = {
            "head_pivot": {"x": WIDTH + 0.5, "y": 0},
            "eyes": {"x": 1, "y": 1},
            "mouth": {"x": 1, "y": HEIGHT + 1},
        }
        self.assertEqual(
            anchor_problems(Definition.model_validate(document(anchors=anchors))),
            [
                Problem("anchors.head_pivot", "(64.5, 0) lies outside the 64x96 canvas"),
                Problem("anchors.mouth", "(1, 97) lies outside the 64x96 canvas"),
            ],
        )


class ImageProblemsTest(CharacterTest):
    def problems(self, data: bytes, layer_format: str) -> list[str]:
        path = self.store / f"layer.{layer_format}"
        path.write_bytes(data)
        return image_problems(path, Definition.model_validate(document(layer_format=layer_format)))

    def test_a_layer_of_the_canvas_size_with_alpha_is_fine(self) -> None:
        self.assertEqual(self.problems(svg(WIDTH, HEIGHT, "body"), "svg"), [])
        self.assertEqual(self.problems(png(WIDTH, HEIGHT, 4, []), "png"), [])

    def test_a_layer_of_another_size_is_reported_with_both_sizes(self) -> None:
        for width, height in ((WIDTH, HEIGHT + 1), (WIDTH - 1, HEIGHT)):
            with self.subTest(width=width, height=height):
                self.assertEqual(
                    self.problems(svg(width, height, "body"), "svg"),
                    [f"is {width}x{height} pixels, but the canvas is 64x96"],
                )

    def test_a_layer_without_alpha_and_of_another_size_reports_both(self) -> None:
        self.assertEqual(
            self.problems(png(10, 20, 2, []), "png"),
            [
                "is 10x20 pixels, but the canvas is 64x96",
                "has no alpha channel, so it cannot be transparent",
            ],
        )

    def test_a_simple_lossy_webp_layer_has_no_alpha_channel(self) -> None:
        self.assertEqual(
            self.problems(webp_lossy(WIDTH, HEIGHT), "webp"),
            ["has no alpha channel, so it cannot be transparent"],
        )

    def test_a_layer_that_is_no_image_of_its_format_says_so(self) -> None:
        self.assertEqual(self.problems(svg(WIDTH, HEIGHT, "body"), "png"), ["is not a PNG image"])

    def test_an_unreadable_layer_is_reported(self) -> None:
        missing = self.store / "missing.svg"
        character = Definition.model_validate(document())
        self.assertEqual(
            image_problems(missing, character), ["cannot be read: No such file or directory"]
        )


class LoadTest(CharacterTest):
    def test_a_valid_character_is_loaded_with_every_layer(self) -> None:
        directory = write_character(self.store, "max", document(), EVERY_LAYER)
        character = load(self.store, "max")
        self.assertEqual(
            character,
            Character(
                id="max",
                directory=directory,
                definition=Definition.model_validate(document()),
                layers={
                    name: directory / "layers" / f"{name}.svg"
                    for name in sorted(EVERY_LAYER, key=lambda name: f"{name}.svg")
                },
                puppet={},
            ),
        )

    def test_a_puppet_is_loaded_with_its_model(self) -> None:
        directory = write_puppet(self.store, "mia")
        character = load(self.store, "mia")
        self.assertEqual(character.definition.kind, "puppet")
        model = directory / "puppet" / "model.inp"
        self.assertEqual(character.puppet, {"model.inp": model})
        self.assertEqual(
            character.files,
            [directory / "character.yml", *character.layers.values(), model],
        )

    def test_puppet_files_are_checked_after_the_layers(self) -> None:
        directory = write_puppet(self.store, "mia")
        (directory / "layers" / "head.svg").unlink()
        (directory / "puppet" / "model.inp").write_bytes(b"broken")
        (directory / "puppet" / "notes.txt").write_text("todo", encoding="utf-8")
        self.assertEqual(
            self.failure("mia"),
            [
                "mia/layers/head.svg: is missing",
                "mia/puppet/notes.txt: is not a file of a puppet: only model.inp and live2d.zip",
                "mia/puppet/model.inp: is not a nijilive puppet: it does not start with TRNSRTS",
            ],
        )

    def test_another_kind_of_character_holds_no_puppet(self) -> None:
        directory = write_character(self.store, "max", document(), EVERY_LAYER)
        (directory / "puppet").mkdir()
        (directory / "puppet" / "model.inp").write_bytes(puppet())
        self.assertEqual(
            self.failure("max"),
            ["max/puppet/model.inp: belongs only to a character of kind puppet"],
        )

    def test_an_id_that_is_not_an_id_is_refused_before_any_path_is_read(self) -> None:
        for character_id in (
            *("Max", "../max", "max/v1", "max\n", ""),
            *("companions/", "companions/Rex", "companions/rex/v1", "companions/../max"),
        ):
            with (
                self.subTest(character_id=character_id),
                self.assertRaises(CharacterError) as raised,
            ):
                load(self.store, character_id)
            self.assertEqual(
                raised.exception.problems, [file_problem(self.store / character_id, NOT_AN_ID)]
            )

    def test_no_character_can_be_called_like_the_folder_of_the_companions(self) -> None:
        self.assertEqual(
            self.failure("companions"),
            ["companions: holds the companions, so no character can have this id"],
        )

    def test_a_missing_character_reports_its_definition_path(self) -> None:
        self.assertEqual(
            self.failure("max"), ["max/character.yml: cannot be read: No such file or directory"]
        )

    def test_layers_are_checked_once_the_definition_is_valid(self) -> None:
        write_character(self.store, "max", document(anchors={}), ["head"])
        self.assertEqual(len(self.failure("max")), 3)

    def test_anchors_then_layer_files_then_layer_images_are_reported(self) -> None:
        anchors = document()["anchors"] | {"eyes": {"x": 1, "y": HEIGHT + 1}}
        directory = write_character(self.store, "max", document(anchors=anchors), EVERY_LAYER)
        (directory / "layers" / "mouth" / "c.svg").unlink()
        (directory / "layers" / "notes.txt").write_text("todo", encoding="utf-8")
        (directory / "layers" / "head.svg").write_bytes(svg(WIDTH, WIDTH, "head"))
        (directory / "layers" / "body.svg").write_bytes(b"<svg/>")
        self.assertEqual(
            self.failure("max"),
            [
                "max/character.yml: anchors.eyes: (1, 97) lies outside the 64x96 canvas",
                "max/layers/mouth/c.svg: is missing",
                "max/layers/notes.txt: is not a layer of the character contract",
                "max/layers/body.svg: is not an SVG document",
                "max/layers/head.svg: is 64x64 pixels, but the canvas is 64x96",
            ],
        )
