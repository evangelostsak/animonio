import unittest
from typing import Any

from pydantic import ValidationError

from animonio.spec.problems import Problem, from_validation_error
from animonio.spec.recipe import Recipe, Style
from tests.unit.character.samples.kit import STYLE, recipe

NOT_AN_ID = "must be lowercase letters and digits joined by single hyphens, such as intro-2"


def problems(model: type[Recipe] | type[Style], document: dict[str, Any]) -> list[Problem]:
    with unittest.TestCase().assertRaises(ValidationError) as raised:
        model.model_validate(document)
    return from_validation_error(raised.exception)


class RecipeTest(unittest.TestCase):
    def test_a_recipe_names_every_part_and_wears_no_accessories_by_default(self) -> None:
        document = recipe()
        del document["accessories"]
        parsed = Recipe.model_validate(document)
        self.assertEqual(parsed.accessories, [])
        self.assertEqual(parsed.outfit["top"].part, "hoodie")
        self.assertEqual((parsed.hair.style, parsed.hair.colour), ("bun", "red"))

    def test_part_names_are_ids_and_every_part_is_required(self) -> None:
        document = recipe(body="Slim")
        del document["mouth"]
        self.assertEqual(
            problems(Recipe, document),
            [Problem("body", NOT_AN_ID), Problem("mouth", "is required")],
        )

    def test_a_recipe_needs_at_least_one_outfit_slot(self) -> None:
        self.assertEqual(
            problems(Recipe, recipe(outfit={})),
            [Problem("outfit", "Dictionary should have at least 1 item after validation, not 0")],
        )


class StyleTest(unittest.TestCase):
    def test_a_style_sets_the_canvas_anchors_palettes_and_outfit_slots(self) -> None:
        style = Style.model_validate(STYLE)
        self.assertEqual(style.outfit, ["bottom", "top"])
        self.assertEqual(style.colours.skin["tan"], "#d9a066")

    def test_colours_are_lowercase_hex_and_palettes_are_not_empty(self) -> None:
        document = {
            **STYLE,
            "colours": {"skin": {"tan": "#D9A066"}, "hair": {}, "outfit": {"navy": "navy"}},
            "outfit": [],
        }
        colour = "must be a colour as # and six lowercase hex digits, such as #2e8b57"
        self.assertEqual(
            problems(Style, document),
            [
                Problem("colours.skin.tan", colour),
                Problem(
                    "colours.hair", "Dictionary should have at least 1 item after validation, not 0"
                ),
                Problem("colours.outfit.navy", colour),
                Problem("outfit", "List should have at least 1 item after validation, not 0"),
            ],
        )
