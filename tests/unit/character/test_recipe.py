import tempfile
import unittest
from pathlib import Path
from typing import Any

import yaml

from animonio.character.errors import CharacterError, FileProblem, file_problem
from animonio.character.recipe import (
    build,
    random_recipe,
    read_recipe,
    title,
    write_recipe,
)
from animonio.spec.models import Voice
from animonio.spec.problems import Problem
from animonio.spec.recipe import Garment, Hair, Recipe
from tests.unit.character.samples.kit import MOUTHS, VOICE, part, recipe, write_style
from tests.unit.character.samples.kit import write_recipe as write_document

TAN, RED, PLACEHOLDER = "#d9a066", "#b5462f", "#ffff00"
NAVY, GREEN = "#1f2f5c", "#2e8b57"
HEAD = '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="96" viewBox="0 0 64 96">\n'


def element(label: str, outfit: str = PLACEHOLDER) -> str:
    drawn = part(label).rstrip()
    return drawn.replace("#ff00ff", TAN).replace("#00ffff", RED).replace("#ffff00", outfit)


def layer(*elements: str) -> str:
    return HEAD + "".join(f"{drawn}\n" for drawn in elements) + "</svg>\n"


class RecipeTest(unittest.TestCase):
    root: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.parts, self.store = self.root / "parts", self.root / "characters"
        self.style = write_style(self.parts, "flat")

    def build(self, **fields: Any) -> None:
        write_document(self.store, "max", recipe(**fields))
        build(self.store, self.parts, "max")

    def read(self, name: str) -> str:
        return (self.store / "max" / "layers" / f"{name}.svg").read_text(encoding="utf-8")

    def problems(self, **fields: Any) -> list[FileProblem]:
        with self.assertRaises(CharacterError) as raised:
            self.build(**fields)
        return raised.exception.problems

    def located(self, *problems: Problem) -> list[FileProblem]:
        path = self.store / "max" / "recipe.yml"
        return [FileProblem(path, problem) for problem in problems]


class BuildTest(RecipeTest):
    def test_every_contract_layer_is_drawn_from_its_parts_in_order(self) -> None:
        write_document(self.store, "max", recipe())
        built = build(self.store, self.parts, "max")
        self.assertEqual(
            sorted(built.layers),
            sorted(["body", "head", "eyes-open", "eyes-closed", *(f"mouth/{m}" for m in MOUTHS)]),
        )
        self.assertEqual(
            self.read("body"),
            layer(
                element("body/slim"),
                element("outfit/bottom/trousers", NAVY),
                element("outfit/top/hoodie", GREEN),
            ),
        )
        self.assertEqual(
            self.read("head"),
            layer(
                element("hair/bun/back"),
                element("face/round"),
                element("brows/arched"),
                element("hair/bun/front"),
                element("accessories/head/cap"),
            ),
        )
        glasses = element("accessories/eyes/glasses")
        self.assertEqual(self.read("eyes-open"), layer(element("eyes/dot/open"), glasses))
        self.assertEqual(self.read("eyes-closed"), layer(element("eyes/dot/closed"), glasses))
        for shape in MOUTHS:
            with self.subTest(shape=shape):
                self.assertEqual(
                    self.read(f"mouth/{shape}"), layer(element(f"mouth/simple/{shape}"))
                )

    def test_the_definition_takes_the_name_and_voice_from_the_recipe_and_the_rest_from_the_style(
        self,
    ) -> None:
        self.build()
        written = yaml.safe_load((self.store / "max" / "character.yml").read_text("utf-8"))
        expected = recipe()
        del expected["name"], expected["voice"]
        self.assertEqual(
            written,
            {
                "name": "Max",
                "kind": "recipe",
                "input": expected,
                "voice": {**VOICE, "settings": {}},
                "canvas": {"width": 64, "height": 96},
                "layer_format": "svg",
                "anchors": {
                    "head_pivot": {"x": 32.0, "y": 40.0},
                    "eyes": {"x": 32.0, "y": 20.0},
                    "mouth": {"x": 32.0, "y": 30.0},
                },
                "provenance": {"models": [], "seeds": [], "workflows": {}, "layers": {}},
            },
        )
        self.assertEqual(
            list(written),
            ["name", "kind", "input", "voice", "canvas", "layer_format", "anchors", "provenance"],
        )

    def test_hair_without_a_back_part_and_no_accessories_draw_only_what_the_recipe_names(
        self,
    ) -> None:
        self.build(hair={"style": "short", "colour": "red"}, accessories=["scarf"])
        self.assertEqual(
            self.read("head"),
            layer(element("face/round"), element("brows/arched"), element("hair/short/front")),
        )
        self.assertEqual(self.read("eyes-open"), layer(element("eyes/dot/open")))
        self.assertTrue(
            self.read("body").endswith(f"{element('accessories/body/scarf')}\n</svg>\n")
        )

    def test_the_same_recipe_always_gives_the_same_bytes(self) -> None:
        self.build()
        directory = self.store / "max"
        first = {path: path.read_bytes() for path in sorted(directory.rglob("*")) if path.is_file()}
        self.build()
        again = {path: path.read_bytes() for path in sorted(directory.rglob("*")) if path.is_file()}
        self.assertEqual(again, first)

    def test_a_rebuild_replaces_every_old_layer(self) -> None:
        stale = self.store / "max" / "layers" / "poses" / "wave.svg"
        stale.parent.mkdir(parents=True)
        stale.write_text(part("wave"), encoding="utf-8")
        self.build()
        self.assertFalse(stale.exists())


class RecipeProblemsTest(RecipeTest):
    def test_every_unknown_part_lists_the_parts_of_its_category(self) -> None:
        fields = {
            "body": "tall",
            "skin": "green",
            "face": "oval",
            "hair": {"style": "mohawk", "colour": "blue"},
            "eyes": "cat",
            "brows": "thin",
            "mouth": "pout",
            "outfit": {
                "bottom": {"part": "trousers", "colour": "navy"},
                "top": {"part": "cape", "colour": "pink"},
            },
            "accessories": ["glasses", "hat"],
        }
        self.assertEqual(
            self.problems(**fields),
            self.located(
                Problem("body", "unknown body type 'tall', expected one of: broad, slim"),
                Problem("skin", "unknown skin tone 'green', expected one of: light, tan"),
                Problem("face", "unknown face shape 'oval', expected one of: round, square"),
                Problem("hair.style", "unknown hair style 'mohawk', expected one of: bun, short"),
                Problem("hair.colour", "unknown hair colour 'blue', expected one of: black, red"),
                Problem("eyes", "unknown eyes 'cat', expected one of: dot, round"),
                Problem("brows", "unknown brows 'thin', expected one of: arched, straight"),
                Problem("mouth", "unknown mouth style 'pout', expected one of: simple, wide"),
                Problem("outfit.top.part", "unknown top 'cape', expected one of: hoodie, shirt"),
                Problem(
                    "outfit.top.colour",
                    "unknown outfit colour 'pink', expected one of: green, navy",
                ),
                Problem(
                    "accessories[1]",
                    "unknown accessory 'hat', expected one of: cap, glasses, scarf",
                ),
            ),
        )
        self.assertFalse((self.store / "max" / "character.yml").exists())

    def test_every_outfit_slot_of_the_style_needs_a_part(self) -> None:
        outfit = {
            "top": {"part": "shirt", "colour": "navy"},
            "shoes": {"part": "boots", "colour": "navy"},
        }
        self.assertEqual(
            self.problems(outfit=outfit),
            self.located(
                Problem("outfit", "needs a part for every slot; missing: bottom"),
                Problem(
                    "outfit.shoes", "unknown outfit slot 'shoes', expected one of: bottom, top"
                ),
            ),
        )
        outfit = {
            "shoes": {"part": "boots", "colour": "navy"},
            "top": {"part": "cape", "colour": "navy"},
        }
        self.assertEqual(
            self.problems(outfit=outfit),
            self.located(
                Problem("outfit", "needs a part for every slot; missing: bottom"),
                Problem(
                    "outfit.shoes", "unknown outfit slot 'shoes', expected one of: bottom, top"
                ),
                Problem("outfit.top.part", "unknown top 'cape', expected one of: hoodie, shirt"),
            ),
        )
        outfit = {"shoes": {"part": "boots", "colour": "navy"}}
        self.assertEqual(
            self.problems(outfit=outfit)[0],
            self.located(Problem("outfit", "needs a part for every slot; missing: bottom, top"))[0],
        )

    def test_an_unknown_style_lists_the_styles_of_the_library(self) -> None:
        write_style(self.parts, "anime")
        self.assertEqual(
            self.problems(style="sketch"),
            self.located(Problem("style", "unknown style 'sketch', expected one of: anime, flat")),
        )

    def test_a_missing_or_misfit_part_stops_the_build_and_keeps_the_old_layers(self) -> None:
        self.build()
        (self.style / "mouth" / "simple" / "g.svg").unlink()
        glasses = self.style / "accessories" / "eyes" / "glasses.svg"
        glasses.write_text(part("glasses", 64, 64), encoding="utf-8")
        before = self.read("mouth/g")
        self.assertEqual(
            self.problems(),
            [
                file_problem(glasses, "is 64x64 pixels, but the canvas of the style is 64x96"),
                file_problem(self.style / "mouth" / "simple" / "g.svg", "is missing"),
            ],
        )
        self.assertEqual(self.read("mouth/g"), before)

    def test_a_missing_or_invalid_recipe_names_its_file(self) -> None:
        path = self.store / "max" / "recipe.yml"
        with self.assertRaises(CharacterError) as raised:
            build(self.store, self.parts, "max")
        self.assertEqual(
            raised.exception.problems,
            [FileProblem(path, Problem("", "cannot be read: No such file or directory"))],
        )
        self.assertEqual(
            self.problems(face=None),
            self.located(Problem("face", "Input should be a valid string")),
        )

    def test_a_character_id_must_be_lowercase_words(self) -> None:
        with self.assertRaises(CharacterError) as raised:
            build(self.store, self.parts, "Max")
        self.assertEqual(
            raised.exception.problems,
            [
                file_problem(
                    self.store / "Max",
                    "is not a character id: lowercase letters and digits joined by single hyphens",
                )
            ],
        )


class RandomTest(RecipeTest):
    VOICE = Voice(engine="speech", model="kokoro", voice="af_heart")

    def test_a_seed_always_draws_the_same_recipe_from_the_library(self) -> None:
        drawn = random_recipe(self.parts, "red-fox", 1, self.VOICE)
        self.assertEqual(
            drawn,
            Recipe(
                name="Red Fox",
                voice=self.VOICE,
                style="flat",
                body="broad",
                skin="tan",
                face="round",
                hair=Hair(style="short", colour="red"),
                eyes="round",
                brows="straight",
                mouth="simple",
                outfit={
                    "bottom": Garment(part="skirt", colour="navy"),
                    "top": Garment(part="hoodie", colour="navy"),
                },
                accessories=["glasses", "scarf"],
            ),
        )
        self.assertEqual(random_recipe(self.parts, "red-fox", 1, self.VOICE), drawn)
        self.assertNotEqual(random_recipe(self.parts, "red-fox", 2, self.VOICE), drawn)

    def test_a_drawn_recipe_builds(self) -> None:
        path = write_recipe(
            self.store, "red-fox", random_recipe(self.parts, "red-fox", 3, self.VOICE)
        )
        self.assertEqual(path, self.store / "red-fox" / "recipe.yml")
        self.assertEqual(read_recipe(path), random_recipe(self.parts, "red-fox", 3, self.VOICE))
        write_recipe(self.store, "red-fox", random_recipe(self.parts, "red-fox", 4, self.VOICE))
        self.assertEqual(read_recipe(path), random_recipe(self.parts, "red-fox", 4, self.VOICE))
        self.assertEqual(build(self.store, self.parts, "red-fox").definition.name, "Red Fox")

    def test_an_empty_library_or_category_names_what_is_missing(self) -> None:
        with self.assertRaises(CharacterError) as raised:
            random_recipe(self.root / "empty", "max", 1, self.VOICE)
        self.assertEqual(
            raised.exception.problems,
            [file_problem(self.root / "empty", "holds no style with a style.yml")],
        )
        for folder, what in (
            ("body", "body types"),
            ("face", "face shapes"),
            ("hair", "hair styles"),
            ("eyes", "eyes"),
            ("brows", "brows"),
            ("mouth", "mouth styles"),
            ("outfit/top", "top parts"),
        ):
            with self.subTest(folder=folder):
                (self.style / folder).rename(self.root / "moved")
                with self.assertRaises(CharacterError) as raised:
                    random_recipe(self.parts, "max", 1, self.VOICE)
                self.assertEqual(
                    raised.exception.problems,
                    [file_problem(self.style / folder, f"holds no {what}")],
                )
                (self.root / "moved").rename(self.style / folder)

    def test_a_recipe_is_written_only_for_a_character_id(self) -> None:
        with self.assertRaises(CharacterError):
            write_recipe(self.store, "Red Fox", random_recipe(self.parts, "max", 1, self.VOICE))
        self.assertFalse(self.store.exists())


class TitleTest(unittest.TestCase):
    def test_the_words_of_an_id_become_a_capitalised_name(self) -> None:
        self.assertEqual(title("max"), "Max")
        self.assertEqual(title("red-fox-2"), "Red Fox 2")
