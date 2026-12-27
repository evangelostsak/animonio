import math
import random
from dataclasses import replace
from typing import Any
from unittest import mock

from animonio.character.figure.action.files import load_action
from animonio.character.figure.action.motion import motion, varied
from animonio.character.figure.action.plan import Order, direction
from animonio.character.figure.action.play import Cue, Move
from animonio.character.figure.contract import BONES, FOUR_LEGGED, TWO_LEGGED
from animonio.spec.models import CharacterElement
from animonio.stages.compose.acting.direct import Scenery, Sights, begun
from animonio.stages.compose.acting.lively.files import Library, situation
from animonio.stages.compose.acting.lively.life import Deed
from animonio.stages.compose.acting.space import POSITION, VIEWER
from animonio.stages.compose.acting.stage import still
from animonio.stages.compose.inputs import ComposeError
from animonio.stages.compose.schedule import Schedule
from tests.repository import ROOT
from tests.unit.character.figure.action.bodies import given
from tests.unit.character.figure.action.test_rig import CloseTest
from tests.unit.stages.compose.acting.lively.roles import (
    DOG,
    DUMMY,
    FPS,
    LIBRARY,
    MEADOW,
    SPACE,
    TIMED,
    character,
    dog,
    scenery,
)

SIGN = {"type": "text", "text": "Hi", "id": "sign", "x": 0.9, "y": 0.2}
OWN = (0.0, 1.0, 0.0)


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
        self.assertEqual(
            role.motions["wave"],
            motion(load_action("wave", TWO_LEGGED, LIBRARY.actions), DUMMY.definition.hands),
        )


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
        made = scenery(character(place="gate"), around=MEADOW)
        shown = made.performer(0).at(0)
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
        found = made.orders(0, {})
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
        early, late = made.orders(1, {})
        own = SPACE.ground(0.5, 1)
        self.assertAlmostEqual(given(early.face)(own), direction(own, SPACE.ground(0.5, 0)))
        self.assertAlmostEqual(given(late.face)(own), direction(own, SPACE.ground(1, 0)))

    def test_a_performer_stands_at_its_place_and_breathes_in_its_own_time(self) -> None:
        made = scenery(
            character({"after": 4, "action": "sit"}, x=0.2, depth=1),
            windows={0: (105, 150)},
            timing=Schedule((), 4.0, math.pi / 2),
        )
        performer = made.performer(0)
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
        acts = ({"after": 1, "go": {"x": 0.7}}, {"after": 2, "face": "left"})
        made = scenery(character(*acts), windows={0: (100, 125)})
        self.assertEqual(len(made.performer(0).plan.aims), 1)
        made = scenery(character(*acts))
        self.assertGreater(len(made.performer(0).plan.aims), 1)

    def test_a_character_sets_off_in_the_walk_of_its_situation(self) -> None:
        settings = [{"after": 2, "holds": ["unwell"]}]
        acts = {"after": 1, "go": {"x": 0.6}}, {"after": 4, "go": {"x": 0.7}}
        made = scenery(character(*acts), windows={0: (105, 160)}, situations=settings)
        usual, slow = (order.motion for order in made.orders(0, {}))
        walk = made.roles[0].motions["walk"]
        gait = situation(LIBRARY, TWO_LEGGED, "unwell").walk
        self.assertEqual(usual, walk)
        self.assertAlmostEqual(given(slow).length, walk.length / gait.pace)
        self.assertAlmostEqual(given(slow).speed, walk.speed * gait.pace * gait.stride)
        self.assertEqual(given(slow).loose, frozenset(BONES))
        self.assertEqual(made.roles[0].motions["idle"].loose, frozenset(BONES))


def follow(after: float, who: str = "max", distance: float = 1) -> dict[str, Any]:
    return {"after": after, "follow": {"who": who, "distance": distance}}


class CompanionTest(CloseTest):
    def test_an_animal_plays_the_actions_made_for_it(self) -> None:
        role = scenery(dog({"action": "bark"}, {"action": "wag"})).roles[0]
        self.assertEqual(list(role.motions), ["bark", "idle", "run", "trot", "wag", "walk"])
        every, tail = frozenset(DOG.skeleton.bones), DOG.skeleton.free
        for name, played in role.motions.items():
            with self.subTest(name=name):
                self.assertEqual(played.loose, tail if name in {"bark", "wag"} else every)
        self.assertIs(role.body.skeleton, DOG.skeleton)

    def test_no_two_animals_move_in_step(self) -> None:
        made = scenery(character(), dog(), character(id="ann"), dog(id="b"), dog(id="c"))
        self.assertIs(made.motions[0], made.motions[0])
        self.assertEqual(made.motions[0], made.roles[0].motions)
        first = random.Random("7/walk/0/pace").random()  # noqa: S311
        for number, rank in ((1, 0), (3, 1), (4, 2)):
            with self.subTest(number=number):
                pace = 0.9 + 0.2 * ((first + 0.618 * rank) % 1)
                for name, played in made.roles[number].motions.items():
                    expected = varied(played, pace, 1, swapped=rank == 1)
                    self.assertAlmostEqual(made.motions[number][name].length, expected.length)
                    turns = made.motions[number][name].turn("leftFrontUpper", 0.2)
                    self.assert_close(turns, expected.turn("leftFrontUpper", 0.2))
        self.assertEqual(
            made.gaits(3), tuple(made.motions[3][name] for name in ("walk", "trot", "run"))
        )
        self.assertEqual(made.gaits(0), (made.motions[0]["walk"],))

    def test_an_animal_walks_trots_and_runs_as_its_situation_has_it(self) -> None:
        made = scenery(dog(), situations=[{"after": 1, "holds": ["tired"]}])
        gait = situation(LIBRARY, FOUR_LEGGED, "tired").walk
        self.assertLess(gait.pace, 1)
        for name in ("walk", "trot", "run"):
            with self.subTest(name=name):
                usual = made.motions[0][name]
                self.assertEqual(made.gait(0, name, 0.9), usual)
                slow = made.gait(0, name, 1)
                self.assertAlmostEqual(slow.length, usual.length / gait.pace)
                self.assertAlmostEqual(slow.speed, usual.speed * gait.pace * gait.stride)

    def test_a_companion_follows_until_it_goes_or_rests_by_itself(self) -> None:
        made = scenery(
            dog(
                follow(1),
                {"after": 1.5, "action": "wag"},
                {"after": 2, "action": "bark"},
                follow(2.5, "ann"),
                {"after": 3, "action": "sit"},
                follow(3.5),
                {"after": 4, "go": {"x": 0.2}},
                follow(4.5, "ann"),
                {"after": 5, "action": "tail-still"},
            ),
            character(),
            character(id="ann"),
            windows={0: (105, 160)},
        )
        self.assertEqual([made.leads(number) for number in made.roles], [{1, 2}, set(), set()])
        self.assertEqual(made.waits, {0: {1, 2}, 1: set(), 2: set()})
        for time, leader in (
            (0.4, None),
            (0.5, 1),
            (1.9, 1),
            (2, 2),
            (2.4, 2),
            (2.5, None),
            (3, 1),
            (3.5, None),
            (4, 2),
            (9, 2),
        ):
            with self.subTest(time=time):
                self.assertEqual(made.leader(0, time), leader)
        self.assertIsNone(made.leader(1, 9))

    def test_followers_make_way_for_those_before_them(self) -> None:
        made = scenery(
            dog(follow(0, "sky"), id="rex"),
            character(),
            dog(follow(0), id="sky", character="sky"),
            character(id="ann"),
        )
        self.assertEqual(made.waits, {0: {1, 2, 3}, 1: set(), 2: {1, 3}, 3: set()})
        self.assertEqual(list(made.performances), [0, 1, 2, 3])

    def assert_orders(self, made: Scenery, *expected: tuple[float, str | None, str]) -> None:
        """Args:
        made: the scene, whose first character is an animal.
        expected: when each order starts, the action that it names, and whether it has the animal
            follow, turn, or go.
        """
        found = made.orders(0, {})
        names = {id(played): name for name, played in made.motions[0].items()}
        self.assertEqual(
            [None if one.motion is None else names.get(id(one.motion), "gait") for one in found],
            [name for _, name, _ in expected],
        )
        self.assertEqual(
            [
                "follow" * (one.chase is not None)
                + "turn" * (one.face is not None)
                + "go" * (one.goal is not None)
                for one in found
            ],
            [what for *_, what in expected],
        )
        self.assert_close([one.starts for one in found], [starts for starts, *_ in expected])

    def test_a_companion_follows_on_after_what_it_does_in_between(self) -> None:
        made = scenery(
            dog(
                follow(1, distance=1.5),
                {"after": 2, "action": "bark"},
                {"after": 2.2, "face": "left"},
                {"after": 2.5, "action": "wag"},
                {"after": 3, "action": "wag", "face": "right"},
                {"after": 5, "action": "sit"},
                follow(5.5),
            ),
            character(),
            windows={0: (105, 160)},
        )
        self.assert_orders(
            made,
            (0.5, None, "follow"),
            (1.5, "bark", ""),
            (1.7, None, "turn"),
            (2.5, None, "turn"),
            (3.5, None, "follow"),
            (4.5, "sit", ""),
            (5, None, "follow"),
        )
        plans: dict[int, Any] = {1: made.performer(1).plan}
        chases: list[Any] = [one.chase for one in made.orders(0, plans) if one.chase is not None]
        self.assertIs(chases[0], chases[1])
        self.assertEqual(
            [(one.number, one.who, one.distance) for one in chases], [(0, 1, 1.5)] * 2 + [(0, 1, 1)]
        )
        self.assertIs(chases[0].plans, plans)

    def test_a_companion_waits_for_the_end_of_an_action_and_stops_following_to_go(self) -> None:
        acts = follow(1), {"after": 2, "action": "bark"}, {"after": 5, "go": {"x": 0.2}}
        made = scenery(dog(*acts, {"after": 5.5, "face": "left"}), character())
        self.assert_orders(
            made,
            (1, None, "follow"),
            (2, "bark", ""),
            (2 + made.motions[0]["bark"].length, None, "follow"),
            (5, "gait", "go"),
            (5.5, None, "turn"),
        )

    def test_a_companion_that_acts_as_it_starts_to_follow_does_both(self) -> None:
        made = scenery(dog(follow(2), {"after": 2, "action": "bark"}), character())
        resumes = 2 + made.motions[0]["bark"].length
        self.assert_orders(made, (2, None, "follow"), (2, "bark", ""), (resumes, None, "follow"))

    def test_going_after_somebody_lasts_until_the_companion_has_arrived(self) -> None:
        made = scenery(dog(follow(0)), character())
        plan = mock.Mock()
        plan.places.moves = (Move(1, 1, 0.1, (0,), (1,)), Move(2, 1.5, 0.1, (1,), (2,)))
        deed = made.way(0, Order(2, None, None, None), plan)
        self.assertEqual((deed.starts, deed.lasts), (2, 1.5))

    def test_an_animal_goes_after_somebody_and_says_so(self) -> None:
        made = scenery(
            dog(follow(0), x=0.3, lively=0),
            character({"after": 1, "go": {"x": 1.5}}, x=0.5),
            character({"after": 1, "go": {"x": -1}}, id="ann", x=0),
            windows={0: (105, 160)},
        )
        performer, own, ways = made.performances[0]
        self.assertEqual(own, [])
        self.assertTrue(ways)
        self.assertEqual({way.does for way in ways}, {"goes after max"})
        self.assertEqual({way.because for way in ways}, {None})
        first = ways[0]
        places = performer.plan.places
        self.assertEqual(places.at(0), places.at(first.starts))
        self.assertNotEqual(places.at(first.starts), places.at(first.ends))
        self.assertGreater(first.starts, 0.4)
        self.assertEqual([deed.does for deed in made.deeds(0)], [way.does for way in ways])

    def test_the_situation_of_who_is_followed_says_how_close_a_companion_is(self) -> None:
        settings = [
            {"after": 1, "holds": ["unwell"], "who": ["max"]},
            {"after": 2, "holds": ["cold"], "who": ["ann"]},
        ]
        made = scenery(character(), character(id="ann"), situations=settings)
        calm, low, cold = (
            situation(LIBRARY, FOUR_LEGGED, name) for name in ("calm", "unwell", "cold")
        )
        self.assertEqual(made.settings(0, FOUR_LEGGED), [(-math.inf, calm), (11, low)])
        self.assertEqual(made.settings(1, FOUR_LEGGED), [(-math.inf, calm), (12, cold)])
        for time, holds in ((10, calm), (10.9, calm), (11, low), (15, low)):
            with self.subTest(time=time):
                self.assertEqual(made.closeness(0, time), holds.following)

    def test_tail_and_ears_play_on_top_of_what_an_animal_does(self) -> None:
        made = scenery(
            dog({"after": 1, "action": "wag"}, {"after": 2, "action": "bark"}, {"face": "left"}),
            character(),
            windows={0: (105, 160)},
        )
        bearing = made.bearings[0]
        self.assertEqual(bearing.kind, FOUR_LEGGED)
        self.assertEqual(bearing.over, [Cue(0.5, made.motions[0]["wag"], 0, 0.35)])
        self.assertEqual((made.bearings[1].kind, made.bearings[1].over), (TWO_LEGGED, []))
        self.assertEqual(bearing.changes, [(-math.inf, situation(LIBRARY, FOUR_LEGGED, "calm"))])

    def test_others_notice_a_sound_and_an_action_but_no_wagging(self) -> None:
        made = scenery(
            dog(
                {"after": 1, "action": "bark", "sound": "bark"},
                {"after": 2, "action": "wag"},
                {"after": 3, "action": "run", "go": {"x": 0.2}},
                {"after": 4, "action": "dig"},
                {"after": 5, "sound": "whine"},
                {"after": 5.5, "look": "ahead"},
            ),
            character(lively=1),
        )
        self.assertEqual(
            [one.because for one in made.reactions(1)],
            ["rex makes the sound bark", "rex plays dig", "rex makes the sound whine"],
        )
        self.assertEqual({one.heard for one in made.reactions(1)}, {False})


class LifeTest(CloseTest):
    SOUNDS = (
        {"asset": "bang", "after": 2, "gain": 1},
        {"asset": "knock", "after": 0, "gain": 0.4},
        {"asset": "late", "after": 5.9, "gain": 1},
    )

    def test_a_character_is_called_by_its_name_and_by_its_number_when_it_shares_it(self) -> None:
        made = scenery(character(), character(id="ann"), character())
        labels = [made.label(number) for number in range(3)]
        self.assertEqual(labels, ["max (elements[0])", "ann", "max (elements[2])"])

    def test_a_situation_holds_for_everybody_or_for_those_it_names(self) -> None:
        made = scenery(
            character(lively=0.5),
            character(id="ann"),
            windows={1: (115, 160)},
            situations=[
                {"after": 1, "holds": ["cold", "dark"]},
                {"after": 3, "holds": ["tired"], "who": ["ann"]},
            ],
        )
        calm, cold, tired = (
            situation(LIBRARY, TWO_LEGGED, *holds)
            for holds in (("calm",), ("cold", "dark"), ("tired",))
        )
        self.assertEqual(made.bearings[0].changes, [(-math.inf, calm), (1, cold)])
        self.assertEqual(made.bearings[1].changes, [(-math.inf, calm), (-0.5, cold), (1.5, tired)])
        self.assertEqual([made.bearings[number].lively for number in (0, 1)], [0.5, 0])
        chance = random.Random("7/walk/1/swaying")  # noqa: S311
        self.assert_close(
            made.bearings[1].phases, [2 * math.pi * chance.random() for _ in range(9)]
        )

    def test_own_files_hold_for_those_whose_legs_they_are_made_for(self) -> None:
        library = Library(ROOT / "examples")
        made = scenery(
            character({"action": "shrug"}, id="ann"),
            dog({"follow": {"who": "ann", "distance": 1}}),
            situations=[{"holds": ["proud"], "who": ["ann"]}, {"after": 2, "holds": ["tired"]}],
        )
        both = scenery(character(), situations=[{"holds": ["proud", "tired"]}])
        for scene in (made, both):
            for number, role in scene.roles.items():
                scene.roles[number] = replace(role, library=library)
        proud, tired = (situation(library, TWO_LEGGED, name) for name in ("proud", "tired"))
        self.assertEqual([one for _, one in made.bearings[0].changes[1:]], [proud, tired])
        self.assertEqual(made.motions[0]["shrug"].length, 2.2)
        calm, after = (situation(library, FOUR_LEGGED, name) for name in ("calm", "tired"))
        self.assertNotEqual(calm.following, after.following)
        self.assertEqual(made.closeness(0, 11), calm.following)
        self.assertEqual(made.closeness(0, 12), after.following)
        self.assertEqual(both.closeness(0, 11), after.following)

    def test_a_character_reacts_to_sounds_and_to_what_others_play(self) -> None:
        acts = (
            {"after": 1, "action": "wave"},
            {"after": 2, "action": "walk", "go": {"x": 0.9}},
            {"after": 3, "expression": "sad"},
        )
        made = scenery(
            character({"after": 4, "action": "jump"}, lively=1),
            character(*acts, id="ann"),
            character({"action": "sit"}, {"after": 4, "action": "jump"}, id="ben"),
            windows={0: (105, 160)},
            sounds=self.SOUNDS,
            situations=[{"after": 1, "holds": ["unwell"]}],
        )
        chance = random.Random("7/walk/0/reactions")  # noqa: S311
        delays = []
        for _ in range(5):
            delays.append(0.2 + 0.3 * chance.random())
            chance.random()
        places = [sound.place for sound in made.life.sounds]
        startle = situation(LIBRARY, TWO_LEGGED, "unwell").startle
        found = made.reactions(0)
        self.assertEqual(
            [(one.heard, one.toward, one.because) for one in found],
            [
                (False, 1, "ann plays wave"),
                (True, places[0], "sound bang"),
                (False, 2, "ben plays jump"),
            ],
        )
        self.assert_close(
            [one.starts for one in found], (0.5 + delays[3], 1.5 + delays[0], 3.5 + delays[4])
        )
        self.assert_close([one.strength for one in found], (0.3, startle, 0.3))

    def test_a_calm_character_reacts_to_all_that_it_is_there_for(self) -> None:
        made = scenery(character(lively=1), sounds=self.SOUNDS)
        found = made.reactions(0)
        self.assertEqual([one.because for one in found], ["sound knock", "sound bang"])
        self.assert_close([one.strength for one in found], (0.4, 1))

    def test_less_lively_reacts_to_less(self) -> None:
        sounds = [{"asset": "bang", "after": number / 10} for number in range(50)]
        counts = [
            len(scenery(character(lively=lively), sounds=sounds).reactions(0))
            for lively in (1, 0.5, 0)
        ]
        self.assertEqual((counts[0], counts[2]), (50, 0))
        self.assertAlmostEqual(counts[1], 25, delta=8)

    def test_an_expression_shows_from_the_time_of_its_act_until_the_next(self) -> None:
        acts = (
            {"after": 1, "expression": "sad"},
            {"after": 2, "look": "viewer"},
            {"after": 3, "expression": "neutral"},
            {"after": 4, "expression": "happy"},
        )
        role = scenery(character(*acts), windows={0: (105, 160)}).roles[0]
        for time, expected in (
            (0.4, None),
            (0.5, "sad"),
            (2.4, "sad"),
            (2.5, None),
            (3.4, None),
            (3.5, "happy"),
            (9, "happy"),
        ):
            with self.subTest(time=time):
                self.assertEqual(role.expression(time), expected)
        self.assertIsNone(scenery(character()).roles[0].expression(1))

    def test_everything_it_does_on_its_own_is_listed_in_the_order_of_time(self) -> None:
        def listed(*acts: dict[str, Any]) -> list[Deed]:
            made = scenery(character(*acts, lively=1), sounds=self.SOUNDS, windows={0: (95, 160)})
            found = made.deeds(0)
            _, own, ways = made.performances[0]
            self.assertTrue(own)
            self.assertEqual(ways, [])
            self.assertTrue(made.looks[0])
            expected = [one.deed for one in own] + [one.deed for one in made.looks[0]]
            others = [deed for deed in found if deed not in expected]
            self.assertEqual(len(found), len(expected) + len(others))
            starts = [deed.starts for deed in found]
            self.assertEqual(starts, sorted(starts))
            self.assertEqual({deed.does for deed in others} - {"looks surprised"}, set())
            for deed in others:
                reaction = next(one for one in made.reactions(0) if one.because == deed.because)
                self.assertEqual((deed.starts, deed.lasts), (reaction.starts, reaction.lasts))
            return others

        both = ["sound knock", "sound bang"]
        for acts, expected in (
            ((), both),
            (({"after": 1, "expression": "sad"},), both[:1]),
            (({"expression": "sad"}, {"after": 1, "expression": "neutral"}), both[1:]),
            (({"after": 4, "expression": "sad"}, {"after": 1, "look": "ahead"}), both),
        ):
            with self.subTest(acts=acts):
                self.assertEqual([deed.because for deed in listed(*acts)], expected)

    def test_its_own_glances_go_between_those_of_the_author(self) -> None:
        made = scenery(
            character(
                {"after": 3, "look": "viewer"}, {"after": 4, "look": "ahead"}, lively=1, x=0.4
            ),
            character({"after": 1, "action": "wave"}, id="ann", x=0.7),
            windows={0: (105, 160)},
            sounds=[{"asset": "bang", "after": 4.5, "gain": 1}],
        )

        def head(time: float) -> tuple[float, float, float]:
            return (time, 5, 6)

        found = made.glances(0, Sights({1: head}, still))
        own = made.looks[0]
        self.assertEqual([look.toward for look in own][:1], [1])
        starts = [glance.starts for glance in found]
        self.assertEqual(starts, sorted(starts))
        times = [time for look in own for time in (look.deed.starts, look.deed.ends)]
        self.assert_close(starts, sorted([2.5, 3.5, *times]))
        aims = {glance.starts: glance.target for glance in found}
        self.assertEqual(given(aims[own[0].deed.starts])(2, OWN), (12.5, 5, 6))
        self.assertIsNone(aims[own[0].deed.ends])
        self.assertEqual(given(aims[2.5])(0, OWN), POSITION)
        x, _, z = made.life.sounds[0].place
        self.assertEqual(own[-1].toward, (x, 0, z))
        self.assertEqual(given(aims[own[-1].deed.starts])(9, (3, 1.5, 4)), (x, 1.5, z))

    def test_a_point_beside_it_counts_from_the_height_of_its_eyes(self) -> None:
        made, sights = scenery(character()), Sights({}, still)
        self.assertEqual(made.sighted((1, -0.5, 2), 10, sights)(3, (7, 1.25, 8)), (1, 0.75, 2))
        self.assertEqual(made.sighted("viewer", 10, sights)(3, OWN), POSITION)
