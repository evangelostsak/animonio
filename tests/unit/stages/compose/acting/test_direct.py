import math
from typing import Any

from animonio.character.figure.action.files import load_action
from animonio.character.figure.action.motion import motion
from animonio.character.figure.action.plan import direction
from animonio.character.figure.action.rig import rig
from animonio.character.figure.files import read_model, read_surface
from animonio.spec.models import CharacterElement
from animonio.stages.compose.acting.direct import Sights, begun
from animonio.stages.compose.acting.space import POSITION, VIEWER
from animonio.stages.compose.acting.stage import still
from animonio.stages.compose.inputs import ComposeError
from animonio.stages.compose.schedule import Schedule
from tests.unit.character.figure.action.test_rig import CloseTest
from tests.unit.stages.compose.acting.roles import (
    DUMMY,
    FPS,
    MEADOW,
    SPACE,
    TIMED,
    character,
    scenery,
)

SIGN = {"type": "text", "text": "Hi", "id": "sign", "x": 0.9, "y": 0.2}
OWN = (0.0, 1.0, 0.0)


def given[Value](value: Value | None) -> Value:
    if value is None:
        message = "expected a value"
        raise AssertionError(message)
    return value


class BegunTest(CloseTest):
    def begun(self, *acts: dict[str, Any], window: tuple[int, int] = (100, 160)) -> list[Any]:
        element = CharacterElement.model_validate(character(*acts))
        found = begun("elements[2]", element, TIMED, window, FPS)
        return [(round(one.starts, 6), one.act.action) for one in found]

    def test_acts_start_with_the_scene_a_line_or_seconds_after_them(self) -> None:
        self.assertEqual(
            self.begun(
                {"line": "l02", "action": "wave"},
                {"after": 0.5, "action": "jump"},
                {"action": "sit"},
                {"line": "l01", "after": 0.25, "action": "point"},
            ),
            [(10, "sit"), (10.5, "jump"), (11.25, "point"), (13, "wave")],
        )

    def test_what_came_before_the_character_is_there_starts_with_it_in_order(self) -> None:
        acts = ({"after": 1, "action": "wave"}, {"action": "sit"}, {"after": 4, "action": "jump"})
        self.assertEqual(
            self.begun(*acts, window=(120, 160)), [(12, "sit"), (12, "wave"), (14, "jump")]
        )

    def test_an_act_after_the_character_has_left_is_reported_with_its_path(self) -> None:
        self.assertEqual(
            self.begun({"after": 1.9, "action": "sit"}, window=(100, 120)), [(11.9, "sit")]
        )
        for after, late in ((2, "0.00"), (3.25, "1.25")):
            with self.subTest(after=after), self.assertRaises(ComposeError) as caught:
                self.begun({"action": "sit"}, {"after": after, "action": "sit"}, window=(100, 120))
            self.assertEqual(
                str(caught.exception),
                f"elements[2].acts[1].after: starts {late} s after the character has left",
            )


class RoleTest(CloseTest):
    def test_a_role_knows_when_it_is_on_screen_and_the_actions_it_plays(self) -> None:
        role = scenery(
            character({"action": "wave"}, {"face": "left"}), windows={0: (105, 140)}
        ).roles[0]
        self.assertEqual((role.enters, role.leaves), (10.5, 14))
        self.assertEqual(role.hands, DUMMY.definition.hands)
        self.assertEqual(list(role.motions), ["idle", "walk", "wave"])
        self.assertEqual(role.motions["wave"], motion(load_action("wave"), DUMMY.definition.hands))


class PlaceTest(CloseTest):
    def test_a_character_stands_where_it_is_going(self) -> None:
        made = scenery(
            SIGN,
            character(
                {"after": 1, "go": {"x": 0.8}}, {"after": 3, "go": {"x": 0.2, "depth": 2}}, depth=1
            ),
            character(x=0.1),
        )
        self.assertEqual(made.names, {"sign": 0, "max": 1})
        first, second = SPACE.ground(0.5, 1), SPACE.ground(0.8, 1)
        for time, place in (
            (10, first),
            (10.9, first),
            (11, second),
            (12.9, second),
            (13, SPACE.ground(0.2, 2)),
        ):
            with self.subTest(time=time):
                self.assert_close(made.stands("max", (5, 6), time), place)
        x, _, z = SPACE.before(0.9, 0.2)
        self.assertEqual(made.stands("sign", (5, 6), 10), (x, z))
        self.assertEqual(made.routes[2], [(-math.inf, SPACE.ground(0.1, 0))])

    def test_a_character_faces_sides_elements_and_places(self) -> None:
        made = scenery(SIGN, character({"after": 1, "go": {"x": 1}}), character(id="ann"))
        own = SPACE.ground(0.2, 1)
        x, _, z = SPACE.before(0.9, 0.2)
        for face, time, heading in (
            ("left", 10, -90),
            ("half-left", 10, -45),
            ("half-right", 10, 45),
            ("right", 10, 90),
            ("viewer", 10, direction(own, VIEWER)),
            ("away", 10, direction(own, VIEWER) + 180),
            ("sign", 10, direction(own, (x, z))),
            ("max", 10, direction(own, SPACE.ground(0.5, 0))),
            ("max", 11, direction(own, SPACE.ground(1, 0))),
            ({"x": 0.9}, 10, 90),
            ({"x": 0.2, "depth": 3}, 10, direction(own, SPACE.ground(0.2, 3))),
        ):
            with self.subTest(face=face, time=time):
                element = CharacterElement.model_validate(character({"face": face}))
                aim: Any = element.acts[0].face
                self.assertAlmostEqual(made.facing(aim, time)(own), heading)


class LookTest(CloseTest):
    def test_a_character_looks_at_the_viewer_elements_and_places(self) -> None:
        asked: list[float] = []

        def head(time: float) -> tuple[float, float, float]:
            asked.append(time)
            return (time, 2, 3)

        made = scenery(SIGN, character(), character(id="ann"))
        for look, target in (
            ("viewer", POSITION),
            ("sign", SPACE.before(0.9, 0.2)),
            ("max", (12.5, 2, 3)),
            ({"x": 0.2}, (SPACE.ground(0.2, -0.5)[0], 1.25, 0.5)),
            ({"x": 0.2, "depth": 3}, (SPACE.ground(0.2, 3)[0], 1.25, -3)),
            ({"x": 0.2, "y": 0.1}, SPACE.behind(0.2, 0.1, -0.5)),
            ({"x": 0.2, "y": 0.1, "depth": 3}, SPACE.behind(0.2, 0.1, 3)),
        ):
            with self.subTest(look=look):
                element = CharacterElement.model_validate(character({"look": look}))
                aim: Any = element.acts[0].look
                sights = Sights({1: head}, still)
                found = made.looking(aim, 10.5, sights)(2, (0.75, 1.25, 0.5))
                self.assert_close(found, target)
        self.assertEqual(asked, [12.5])

    def test_glances_count_from_when_the_character_comes_on_screen(self) -> None:
        made = scenery(
            character(
                {"after": 1, "look": "viewer"}, {"action": "wave"}, {"line": "l02", "look": "ahead"}
            ),
            windows={0: (105, 160)},
        )
        first, second = made.glances(0, Sights({}, still))
        self.assert_close((first.starts, second.starts), (0.5, 2.5))
        self.assertIsNone(second.target)
        self.assertEqual(given(first.target)(0, OWN), POSITION)


class EnvironmentTest(CloseTest):
    OWN = (1.0, -2.0)

    def test_a_character_stands_at_places_of_the_environment(self) -> None:
        made = scenery(
            character({"after": 1, "go": "well"}, {"after": 2, "go": {"across": 3}}, place="gate"),
            character(id="ann", across=-1.5, depth=2),
            around=MEADOW,
        )
        for time, place in ((10, (-2, -1)), (11, (1.5, -0.5)), (12, (3, -0.5))):
            with self.subTest(time=time):
                self.assertEqual(made.stands("max", self.OWN, time), place)
        self.assertEqual(made.stands("ann", self.OWN, 12), (-1.5, -2))
        self.assertEqual(made.stands("gate", self.OWN, 12), (-2, -1))
        self.assertEqual(made.stands("oak", self.OWN, 12), (-1, -3))

    def test_without_an_environment_there_are_no_places(self) -> None:
        self.assertEqual(scenery(character()).spots, {})

    def test_a_character_faces_the_viewer_wherever_the_camera_is(self) -> None:
        made = scenery(SIGN, character(), around=MEADOW)
        x, _, z = SPACE.before(0.9, 0.2)
        for face, heading in (
            ("viewer", 0),
            ("away", 180),
            ("left", -90),
            ("oak", direction(self.OWN, (-1, -3))),
            ("gate", direction(self.OWN, (-2, -1))),
            ("sign", direction((0, 0), (x, z))),
        ):
            with self.subTest(face=face):
                self.assertAlmostEqual(made.facing(face, 10)(self.OWN), heading)

    def test_a_character_starts_towards_the_viewer(self) -> None:
        body = rig(read_model(DUMMY.model).bones, read_surface(DUMMY, "plain"))
        made = scenery(character(place="gate"), around=MEADOW)
        shown = made.performer(0, body).at(0)
        self.assertEqual((shown.place, shown.heading), ((-2, -1), 0))

    def test_looks_at_the_screen_move_with_the_camera(self) -> None:
        asked: list[float] = []

        def moved(time: float) -> tuple[float, float, float]:
            asked.append(time)
            return (1, 2, -4)

        across, up, near = SPACE.before(0.9, 0.2)
        for look, target in (
            ("viewer", (POSITION[0] + 1, POSITION[1] + 2, POSITION[2] - 4)),
            ("sign", (across + 1, up + 2, near - 4)),
            ("oak", (-1, 1.25, -3)),
            ("sign-post", (2, 1, -1)),
            ("gate", (-2, 1.5, -1)),
            ({"across": 2}, (2, 1.5, 0.5)),
            ({"across": 2, "depth": 3}, (2, 1.5, -3)),
            ({"across": 2, "y": 0.1, "depth": 3}, (2, SPACE.behind(0.5, 0.1, 3)[1], -3)),
        ):
            with self.subTest(look=look):
                element = CharacterElement.model_validate(character({"look": look}))
                aim: Any = element.acts[0].look
                around = MEADOW.model_copy(
                    update={"things": MEADOW.things | {"sign-post": MEADOW.things["sign"]}}
                )
                made = scenery(SIGN, character(), around=around)
                found = made.looking(aim, 10.5, Sights({}, moved))(2, (0.75, 1.5, 0.5))
                self.assert_close(found, target)
        self.assertEqual(asked, [12.5, 12.5])


class OrderTest(CloseTest):
    def test_only_what_moves_the_body_is_an_order(self) -> None:
        made = scenery(
            character(
                {"look": "viewer"},
                {"after": 1, "go": {"x": 0.8}, "expression": "happy"},
                {"after": 2, "action": "run", "go": {"x": 0.1, "depth": 1}, "face": "left"},
                {"after": 3, "face": "right"},
                {"after": 4, "action": "wave"},
                {"after": 5, "hands": {"left": "open"}},
            ),
            windows={0: (105, 160)},
        )
        motions = made.roles[0].motions
        found = made.orders(0)
        self.assert_close([one.starts for one in found], (0.5, 1.5, 2.5, 3.5))
        self.assertEqual(
            [one.motion for one in found],
            [motions["walk"], motions["run"], None, motions["wave"]],
        )
        self.assertEqual(
            [one.goal for one in found],
            [SPACE.ground(0.8, 0), SPACE.ground(0.1, 1), None, None],
        )
        faces = [None if one.face is None else one.face((0, 0)) for one in found]
        self.assertEqual(faces, [None, -90, 90, None])

    def test_a_character_faces_where_the_element_is_when_the_act_starts(self) -> None:
        made = scenery(
            character({"after": 1, "go": {"x": 1}}),
            character({"face": "max"}, {"after": 2, "face": "max"}, id="ann"),
        )
        early, late = made.orders(1)
        own = SPACE.ground(0.5, 1)
        self.assertAlmostEqual(given(early.face)(own), direction(own, SPACE.ground(0.5, 0)))
        self.assertAlmostEqual(given(late.face)(own), direction(own, SPACE.ground(1, 0)))

    def test_a_performer_stands_at_its_place_and_breathes_in_its_own_time(self) -> None:
        body = rig(read_model(DUMMY.model).bones, read_surface(DUMMY, "plain"))
        made = scenery(
            character({"after": 4, "action": "sit"}, x=0.2, depth=1),
            windows={0: (105, 150)},
            timing=Schedule((), 4.0, math.pi / 2),
        )
        performer = made.performer(0, body)
        idle, sit = performer.plan.cues
        motions = made.roles[0].motions
        self.assertIs(idle.motion, motions["idle"])
        self.assertAlmostEqual(idle.since, motions["idle"].length / 4)
        self.assertEqual((sit.starts, sit.motion), (3.5, motions["sit"]))
        shown = performer.at(0)
        place = SPACE.ground(0.2, 1)
        self.assertEqual(shown.place, place)
        self.assertAlmostEqual(shown.heading, direction(place, VIEWER))
        self.assertGreater(shown.heading, 5)

    def test_nothing_starts_after_the_character_has_left(self) -> None:
        body = rig(read_model(DUMMY.model).bones, read_surface(DUMMY, "plain"))
        acts = ({"after": 1, "go": {"x": 0.7}}, {"after": 2, "face": "left"})
        made = scenery(character(*acts), windows={0: (100, 125)})
        self.assertEqual(len(made.performer(0, body).plan.aims), 1)
        made = scenery(character(*acts))
        self.assertGreater(len(made.performer(0, body).plan.aims), 1)
