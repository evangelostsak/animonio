import unittest
from typing import Any

from animonio.spec.acts import Around, acting, name_of, name_problems, named
from animonio.spec.models import Project, Scene
from tests.unit.pipeline.documents import LINE, with_scene

FACES = "away, half-left, half-right, left"


def character(name: str = "max", *acts: dict[str, Any], **fields: object) -> dict[str, Any]:
    return {"type": "character", "character": name, "acts": list(acts), **fields}


def follow(who: str) -> dict[str, Any]:
    return {"follow": {"who": who, "distance": 1}}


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
            problems(
                character("max", {"face": "max"}),
                character("ann", {"look": "me"}, id="me"),
                character("bob", place="bob"),
                environment="forest@v2",
            ),
            [
                "scenes[3].elements[0].acts[0].face: 'max' is the character itself",
                "scenes[3].elements[1].acts[0].look: 'me' is the character itself",
                "scenes[3].elements[2].place: 'bob' is the character itself",
            ],
        )

    def test_a_companion_follows_an_element_of_the_scene_that_is_not_itself(self) -> None:
        self.assertEqual(problems(character("rex", follow("max")), character()), [])
        self.assertEqual(
            problems(character("rex", {"sound": "bark"}, follow("sun")), character()),
            [
                (
                    "scenes[3].elements[0].acts[1].follow.who: unknown name 'sun', "
                    "expected one of: max, rex"
                )
            ],
        )
        (alone,) = problems(character("rex", follow("rex")))
        self.assertTrue(alone.startswith("scenes[3].elements[0].acts[0].follow.who: "), alone)

    def test_nobody_follows_in_a_circle(self) -> None:
        chain = character("rex", follow("sky")), character("sky", follow("max")), character()
        self.assertEqual(problems(*chain), [])
        self.assertEqual(
            problems(
                character(),
                character("sky", {"sound": "bark"}, follow("max"), follow("ann")),
                character("ann", follow("rex")),
                character("rex", follow("sky")),
            ),
            ["scenes[3].elements[1].acts: sky, ann, rex follow each other in a circle"],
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

    def test_a_name_of_a_place_needs_an_environment(self) -> None:
        shown = character("max", {"go": "gate"}, place="gate")
        none = "unknown name 'gate', expected one of: (none declared)"
        self.assertEqual(
            problems(shown),
            [
                f"scenes[3].elements[0].place: {none}",
                f"scenes[3].elements[0].acts[0].go: {none}",
            ],
        )
        self.assertEqual(problems(shown, environment="forest@v2"), [])

    def test_the_camera_names_lines_and_elements(self) -> None:
        shots = [{"line": "l01", "show": ["ann"]}, {"line": "l07", "show": ["gate", "max"]}]
        self.assertEqual(
            problems(
                character(),
                character(),
                character("ann", {"line": "l08", "action": "wave"}),
                environment="forest@v2",
                camera=shots,
            ),
            [
                "scenes[3].elements[2].acts[0].line: unknown line 'l08', expected one of: l01",
                "scenes[3].camera[1].line: unknown line 'l07', expected one of: l01",
                (
                    "scenes[3].camera[1].show[1]: 'max' names more than one element, so give them "
                    "an id"
                ),
            ],
        )

    def test_the_situations_name_lines_and_characters(self) -> None:
        settings = [
            {"holds": ["cold"]},
            {"line": "l01", "holds": ["dark"], "who": ["max", "viewer", "ann"]},
            {"line": "l07", "holds": ["dark"]},
        ]
        self.assertEqual(
            problems(
                character(),
                character("ann"),
                character("ann"),
                environment="forest@v2",
                situations=settings,
            ),
            [
                "scenes[3].situations[2].line: unknown line 'l07', expected one of: l01",
                (
                    "scenes[3].situations[1].who[2]: 'ann' names more than one element, so give "
                    "them an id"
                ),
            ],
        )
        self.assertEqual(
            problems(character(), character("ann"), situations=settings[:2]),
            [
                "scenes[3].situations[1].who[1]: unknown name 'viewer', expected one of: ann, max",
            ],
        )

    def test_names_are_checked_before_acts(self) -> None:
        self.assertEqual(
            problems(character("max", {"face": "sun"}), text(id="left"))[0],
            "scenes[3].elements[1].id: 'left' is the name of a direction",
        )


class AroundTest(unittest.TestCase):
    AROUND = Around(("gate", "well"), ("oak",))

    def problems(self, *elements: dict[str, Any], **fields: object) -> list[str]:
        shown = scene(*elements, environment="forest@v2", **fields)
        return [str(problem) for problem in name_problems("scenes[3]", shown, self.AROUND)]

    def test_characters_and_the_camera_use_the_names_of_the_environment(self) -> None:
        acts = [{"go": "well"}, {"face": "oak"}, {"face": "gate"}, {"look": "oak"}]
        self.assertEqual(
            self.problems(
                character("max", *acts, {"go": {"across": 1}}, place="gate"),
                text(id="sign"),
                camera=[{"show": ["max", "gate", "oak", "sign"]}],
            ),
            [],
        )

    def test_a_character_goes_only_to_places(self) -> None:
        known = "expected one of: gate, well"
        self.assertEqual(
            self.problems(character("max", {"go": "oak"}, place="oak"), text(id="sign")),
            [
                f"scenes[3].elements[0].place: unknown name 'oak', {known}",
                f"scenes[3].elements[0].acts[0].go: unknown name 'oak', {known}",
            ],
        )

    def test_unknown_names_list_everything_that_is_there(self) -> None:
        self.assertEqual(
            self.problems(
                text(),
                character("max", {"action": "wave"}, {"face": "sun", "look": "moon"}),
                camera=[{}, {"show": ["max", "star"]}],
            ),
            [
                (
                    f"scenes[3].elements[1].acts[1].face: unknown name 'sun', expected one of: "
                    f"{FACES.replace('half-left', 'gate, half-left', 1)}, max, oak, right, viewer, "
                    "well"
                ),
                (
                    "scenes[3].elements[1].acts[1].look: unknown name 'moon', expected one of: "
                    "ahead, gate, max, oak, viewer, well"
                ),
                (
                    "scenes[3].camera[1].show[1]: unknown name 'star', expected one of: "
                    "gate, max, oak, well"
                ),
            ],
        )

    def test_an_element_does_not_share_a_name_with_the_environment(self) -> None:
        self.assertEqual(
            self.problems(text(id="gate"), character("oak"), character("oak"), text(id="sign")),
            [
                "scenes[3].elements[0]: 'gate' is also the name of a place",
                "scenes[3].elements[1]: 'oak' is also the name of a thing",
                "scenes[3].elements[2]: 'oak' is also the name of a thing",
            ],
        )
