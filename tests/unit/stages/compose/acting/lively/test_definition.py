import unittest
from typing import Any

from pydantic import ValidationError

from animonio.stages.compose.acting.lively.definition import Situation

SITUATION: dict[str, Any] = {
    "glances": {"every": 5, "around": 1},
    "movements": {"every": 6, "kinds": {"bounce": 1}},
}


def errors(document: object) -> list[tuple[object, ...]]:
    try:
        Situation.model_validate(document)
    except ValidationError as error:
        return [(*details["loc"], details["type"]) for details in error.errors()]
    return []


class SituationTest(unittest.TestCase):
    def test_a_situation_changes_nothing_that_it_does_not_name(self) -> None:
        found = Situation.model_validate(SITUATION)
        self.assertEqual((found.walk.pace, found.walk.stride, found.startle), (1, 1, 1))
        self.assertEqual((found.sway, found.tremble, found.face), (0, 0, {}))
        for posture in (found.stand, found.walk):
            self.assertEqual(posture.turns, {})
            self.assertEqual([value for _, value in posture.hips], [None] * 3)
        glances = found.glances
        self.assertEqual((glances.viewer, glances.others, glances.ground), (0, 0, 0))

    def test_glances_and_movements_are_required(self) -> None:
        self.assertEqual(
            errors({"glances": {}}),
            [
                ("glances", "every", "missing"),
                ("glances", "around", "missing"),
                ("movements", "missing"),
            ],
        )
        self.assertEqual(
            errors(SITUATION | {"movements": {"every": 6, "kinds": {}}}),
            [("movements", "kinds", "too_short")],
        )

    def test_every_number_has_its_limits(self) -> None:
        for path, low, high in (
            (("walk", "pace"), 0.4, 1.5),
            (("walk", "stride"), 0.4, 1.3),
            (("sway",), 0, 10),
            (("tremble",), 0, 5),
            (("startle",), 0, 2),
            (("face", "eyes/half"), 0, 1),
            (("glances", "every"), 1, 60),
            (("movements", "every"), 1, 60),
        ):
            for value, expected in (
                (low, []),
                (high, []),
                (low - 0.01, [(*path, "greater_than_equal")]),
                (high + 0.01, [(*path, "less_than_equal")]),
            ):
                with self.subTest(path=path, value=value):
                    first, *rest = path
                    given: object = value
                    if rest:
                        given = SITUATION.get(first, {}) | {rest[0]: value}
                    self.assertEqual(errors(SITUATION | {first: given}), expected)

    def test_a_character_can_always_look_around_and_never_moves_less_than_never(self) -> None:
        self.assertEqual(
            errors(SITUATION | {"glances": {"every": 5, "around": 0, "viewer": -1}}),
            [
                ("glances", "viewer", "greater_than_equal"),
                ("glances", "around", "greater_than"),
            ],
        )
        self.assertEqual(
            errors(SITUATION | {"movements": {"every": 5, "kinds": {"bounce": 0}}}),
            [("movements", "kinds", "bounce", "greater_than")],
        )
