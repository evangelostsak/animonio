import unittest
from typing import Any

from animonio.spec.acts import acting, name_of, named
from animonio.spec.models import Project, Scene
from tests.unit.documents import LINE, with_scene

FACES = "away, half-left, half-right, left"


def character(name: str = "max", *acts: dict[str, Any], **fields: object) -> dict[str, Any]:
    return {"type": "character", "character": name, "acts": list(acts), **fields}


def text(**fields: object) -> dict[str, Any]:
    return {"type": "text", "text": "Hi", **fields}


def scene(*elements: dict[str, Any], **fields: object) -> Scene:
    return Project.model_validate(with_scene(elements=list(elements), **fields)).scenes[0]


def problems(*elements: dict[str, Any], **fields: object) -> list[str]:
    return [str(problem) for problem in acting("scenes[3]", scene(*elements, **fields))]


class NameTest(unittest.TestCase):
    def test_a_character_is_known_by_its_own_id_until_it_gets_another(self) -> None:
        shown = scene(
            character(),
            character(id="twin"),
            text(),
            text(id="sign"),
            character("ann"),
            character(),
        )
        names = [name_of(element) for element in shown.elements]
        self.assertEqual(names, ["max", "twin", None, "sign", "ann", "max"])
        self.assertEqual(named(shown), {"max": [0, 5], "twin": [1], "sign": [3], "ann": [4]})

    def test_a_character_may_appear_twice_while_nothing_names_it(self) -> None:
        self.assertEqual(problems(character(), character(), text(id="sign")), [])

    def test_an_id_names_one_element_of_its_scene(self) -> None:
        self.assertEqual(
            problems(character(), text(id="max"), text(id="sign"), text(id="sign")),
            [
                "scenes[3].elements[1].id: 'max' names more than one element of the scene",
                "scenes[3].elements[2].id: 'sign' names more than one element of the scene",
                "scenes[3].elements[3].id: 'sign' names more than one element of the scene",
            ],
        )

    def test_an_id_is_not_a_direction(self) -> None:
        for name in ("viewer", "left", "half-left", "half-right", "right", "away", "ahead"):
            with self.subTest(name=name):
                self.assertEqual(
                    problems(text(id=name)),
                    [f"scenes[3].elements[0].id: {name!r} is the name of a direction"],
                )


class ActTest(unittest.TestCase):
    def test_a_character_turns_to_directions_elements_and_places(self) -> None:
        faces = ("viewer", "left", "half-left", "half-right", "right", "away", "sign", {"x": 1})
        looks = ("ahead", "viewer", "sign", "ann", {"x": 1, "y": 0})
        acts = [{"face": face} for face in faces] + [{"look": look} for look in looks]
        self.assertEqual(problems(text(id="sign"), character("max", *acts), character("ann")), [])

    def test_unknown_lines_and_names_are_reported_with_their_path(self) -> None:
        acts = ({"line": "l01", "action": "wave"}, {"line": "l07", "face": "ahead", "look": "left"})
        self.assertEqual(
            problems(
                text(),
                character("max", *acts),
                character("ann", {"face": "sun"}),
                lines=[dict(LINE), {**LINE, "id": "l02"}],
            ),
            [
                "scenes[3].elements[1].acts[1].line: unknown line 'l07', expected one of: l01, l02",
                (
                    "scenes[3].elements[1].acts[1].face: unknown name 'ahead', expected one of: "
                    f"ann, {FACES}, max, right, viewer"
                ),
                (
                    "scenes[3].elements[1].acts[1].look: unknown name 'left', expected one of: "
                    "ahead, ann, max, viewer"
                ),
                (
                    "scenes[3].elements[2].acts[0].face: unknown name 'sun', expected one of: "
                    f"ann, {FACES}, max, right, viewer"
                ),
            ],
        )

    def test_a_character_cannot_turn_to_itself(self) -> None:
        self.assertEqual(
            problems(character("max", {"face": "max"}), character("ann", {"look": "me"}, id="me")),
            [
                "scenes[3].elements[0].acts[0].face: 'max' is the character itself",
                "scenes[3].elements[1].acts[0].look: 'me' is the character itself",
            ],
        )

    def test_a_name_that_stands_for_two_elements_is_unclear(self) -> None:
        message = "'max' names more than one element, so give them an id"
        self.assertEqual(
            problems(
                character(), character("max", {"look": "max"}), character("ann", {"face": "max"})
            ),
            [
                f"scenes[3].elements[1].acts[0].look: {message}",
                f"scenes[3].elements[2].acts[0].face: {message}",
            ],
        )

    def test_names_are_checked_before_acts(self) -> None:
        self.assertEqual(
            problems(character("max", {"face": "sun"}), text(id="left"))[0],
            "scenes[3].elements[1].id: 'left' is the name of a direction",
        )
