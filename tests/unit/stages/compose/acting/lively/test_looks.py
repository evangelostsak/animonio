import math
import random
from collections.abc import Sequence
from dataclasses import replace
from typing import Any
from unittest import mock

from animonio.character.figure.action.motion import motion
from animonio.character.figure.action.plan import direction
from animonio.character.figure.contract import FOUR_LEGGED, TWO_LEGGED
from animonio.stages.compose.acting.direct import Scenery
from animonio.stages.compose.acting.lively.files import movement, situation
from animonio.stages.compose.acting.lively.life import Deed, Reaction, Speech
from animonio.stages.compose.acting.lively.looks import Look, Watcher, blocked, looks
from animonio.stages.compose.acting.lively.moves import small
from animonio.stages.timeline.layout import LineTime, SceneTime
from tests.unit.character.figure.action.test_rig import CloseTest
from tests.unit.stages.compose.acting.lively.roles import (
    DUMMY,
    LIBRARY,
    MEADOW,
    character,
    dog,
    scenery,
)

LONG = SceneTime("walk", 0, 3000, (LineTime("l01", 100, 110),))
SCRATCH, SHIFT = (
    small(motion(movement(name, TWO_LEGGED, LIBRARY), DUMMY.definition.hands), DUMMY.skeleton)
    for name in ("scratch-head", "shift-weight")
)


def spoken(made: Scenery, *speeches: Speech) -> Scenery:
    return replace(made, life=replace(made.life, speeches=speeches))


def watcher(made: Scenery, number: int = 0) -> Watcher:
    return Watcher(made, number, {one: made.performer(one).plan for one in made.roles})


def spans(found: Sequence[Look]) -> list[tuple[float, float]]:
    return [(look.deed.starts, look.deed.ends) for look in found]


def free(found: Sequence[Look], taken: Sequence[tuple[float, float]]) -> list[Look]:
    """Returns the looks that keep 0.2 seconds from everything that is taken."""
    return [
        look
        for look in found
        if all(
            look.deed.ends + 0.2 <= starts or ends + 0.2 <= look.deed.starts
            for starts, ends in taken
        )
    ]


def drawn(seed: str) -> random.Random:
    return random.Random(f"7/walk/{seed}")  # noqa: S311


class LookCase(CloseTest):
    def assert_looks(self, found: Sequence[Look], expected: Sequence[Look]) -> None:
        self.assertEqual(
            [(look.deed.does, look.deed.because) for look in found],
            [(look.deed.does, look.deed.because) for look in expected],
        )
        self.assert_close(spans(found), spans(expected))
        for look, wanted in zip(found, expected, strict=True):
            if isinstance(wanted.toward, tuple):
                self.assert_close(look.toward, wanted.toward)
            else:
                self.assertEqual(look.toward, wanted.toward)


class BlockedTest(LookCase):
    def blocked(self, *acts: dict[str, Any], **fields: Any) -> list[tuple[float, float]]:
        made = scenery(character(*acts), **fields)
        return blocked(made.roles[0], made.performer(0).plan)

    def test_the_look_of_the_author_holds_until_it_ends_it(self) -> None:
        found = self.blocked(
            {"after": 1, "look": "viewer"},
            {"after": 2, "expression": "happy"},
            {"after": 3, "look": "ahead"},
            {"after": 4, "look": {"x": 0.2}},
            windows={0: (105, 160)},
        )
        self.assert_close(found[0], (0.5, 2.5))
        self.assertEqual(found[1:], [(3.5, math.inf)])
        self.assertEqual(self.blocked(), [])

    def test_an_action_of_the_author_holds_the_head_and_walking_does_not(self) -> None:
        self.assertEqual(self.blocked({"after": 1, "go": {"x": 0.7}}, timed=LONG), [])
        made = scenery(character({"after": 1, "action": "wave"}), timed=LONG)
        ((starts, ends),) = blocked(made.roles[0], made.performer(0).plan)
        self.assertEqual((starts, ends), (1, made.performer(0).plan.cues[2].starts))

    def test_an_action_that_stays_leaves_the_head_free_when_it_is_done(self) -> None:
        made = scenery(character({"after": 1, "action": "sit"}), timed=LONG)
        role, plan = made.roles[0], made.performer(0).plan
        idle, sit = plan.cues
        self.assertEqual(blocked(role, plan), [(1, 1 + sit.motion.length)])
        late = replace(plan, cues=(idle, replace(sit, since=0.5)))
        self.assertEqual(blocked(role, late), [(1, 0.5 + sit.motion.length)])
        short = replace(plan, cues=(idle, sit, replace(idle, starts=1.25)))
        self.assertEqual(blocked(role, short), [(1, 1.25)])

    def test_a_hand_at_the_head_holds_it_and_other_small_movements_do_not(self) -> None:
        made = scenery(character(), timed=LONG)
        role, plan = made.roles[0], made.performer(0).plan
        (idle,) = plan.cues
        cues = (
            idle,
            replace(idle, starts=1, motion=SHIFT),
            replace(idle, starts=3, motion=SCRATCH),
            replace(idle, starts=6),
        )
        self.assertEqual(blocked(role, replace(plan, cues=cues)), [(3, 6)])


class WatcherTest(CloseTest):
    def test_it_knows_the_others_on_screen_and_where_they_are(self) -> None:
        made = scenery(
            character(x=0.2),
            character({"after": 20, "go": {"x": 0.9}}, id="ann", x=0.6),
            character(id="ben", x=0.8),
            windows={0: (50, 3000), 1: (100, 400), 2: (0, 200)},
            timed=LONG,
        )
        found = watcher(made)
        self.assertEqual(found.leaves, 295)
        for time, others in (
            (0, [2]),
            (4.9, [2]),
            (5, [1, 2]),
            (14.9, [1, 2]),
            (15, [1]),
            (34.9, [1]),
            (35, []),
        ):
            with self.subTest(time=time):
                self.assertEqual(found.others(time), others)
        self.assert_close(found.spot(1, 14.9), made.space.ground(0.6, 0))
        self.assert_close(found.spot(1, 34), made.space.ground(0.9, 0))
        halfway = made.performer(1).plan.places.at(11)
        self.assertNotEqual(halfway, made.performer(1).plan.places.at(12))
        self.assert_close(found.spot(1, 16), halfway)

    def test_it_sees_only_what_its_neck_lets_it(self) -> None:
        made = scenery(
            character({"face": "right"}, x=0.5),
            character(id="ann", x=0.9),
            character(id="ben", x=0.1),
            timed=LONG,
        )
        found = watcher(made)
        self.assertTrue(found.sees(1, 10))
        self.assertFalse(found.sees(2, 10))
        self.assertTrue(found.sees("viewer", 10))
        x, z = found.spot(0, 10)
        for aside, seen in ((100, True), (100.5, False), (-100, True), (-100.5, False)):
            with self.subTest(aside=aside):
                turned = math.radians(90 + aside)
                point = (x + math.sin(turned), 0.4, z + math.cos(turned))
                self.assertEqual(found.sees(point, 10), seen)
        away = watcher(scenery(character({"face": "away"}), timed=LONG))
        self.assertFalse(away.sees("viewer", 10))

    def test_in_an_environment_the_viewer_is_in_front(self) -> None:
        made = scenery(character({"face": {"across": 9}}, across=-2, depth=1), around=MEADOW)
        found = watcher(made)
        (heading,) = made.performer(0).plan.headings.at(3)
        self.assertGreater(heading, 89)
        self.assertTrue(found.sees("viewer", 3))
        own = found.spot(0, 3)
        turned = scenery(character({"face": "half-left"}, across=9, depth=1), around=MEADOW)
        far = watcher(turned)
        self.assertGreater(abs(direction(own, (0, 5))), 5)
        self.assertTrue(far.sees("viewer", 3))

    def test_a_point_beside_it_counts_from_where_it_stands_and_faces(self) -> None:
        found = watcher(scenery(character({"face": "right"}, x=0.7, depth=1), timed=LONG))
        x, z = found.spot(0, 10)
        self.assert_close(found.beside(10, 0, 4, 0.5), (x + 4, 0.5, z))
        self.assert_close(found.beside(10, 90, 2, -0.5), (x, -0.5, z - 2))


class ReactingTest(LookCase):
    def test_it_looks_at_what_it_reacts_to(self) -> None:
        made = scenery(character(), character(id="ann"), timed=LONG)
        reactions = [
            Reaction(5, 1, heard=True, toward=(3, 0, 1), because="sound bang"),
            Reaction(9, 0.3, heard=False, toward=1, because="ann plays wave"),
        ]
        looking = watcher(made)
        with mock.patch.object(Scenery, "reactions", return_value=reactions) as asked:
            found = list(looking.reacting())
        asked.assert_called_once_with(0)
        self.assertEqual(
            found,
            [
                Look(
                    Deed(5, reactions[0].lasts, "looks where the sound came from", "sound bang"),
                    (3, 0, 1),
                ),
                Look(Deed(9, reactions[1].lasts, "looks at ann", "ann plays wave"), 1),
            ],
        )


class ListeningTest(LookCase):
    def test_it_looks_at_who_speaks_again_and_again(self) -> None:
        made = spoken(
            scenery(
                character(),
                character(id="ann", character="ann"),
                character(id="ben", character="ben"),
                windows={0: (20, 3000)},
                timed=LONG,
            ),
            Speech("ann", 10, 30),
            Speech("max", 40, 50),
            Speech("ben", 60, 61),
            Speech("bob", 70, 80),
        )
        chance, expected = drawn("0/listening"), []
        for number, name, starts, ends in ((1, "ann", 8, 28), (0, "", 38, 48), (2, "ben", 58, 59)):
            time = starts + 0.15 + 0.35 * chance.random()
            while time < ends:
                lasts = 1.5 + 2.5 * chance.random()
                if number:
                    deed = Deed(time, lasts, f"looks at {name}", f"{name} speaks")
                    expected.append(Look(deed, number))
                time += lasts + 0.6 + chance.random()
        self.assert_looks(list(watcher(made).listening()), expected)
        self.assertGreater(len([one for one in expected if one.toward == 1]), 3)

    def test_it_listens_from_when_it_comes_until_it_leaves(self) -> None:
        made = spoken(
            scenery(
                character(),
                character(id="ann", character="ann"),
                windows={0: (100, 200)},
                timed=LONG,
            ),
            Speech("ann", 2, 9),
            Speech("ann", 9.5, 60),
        )
        chance = drawn("0/listening")
        chance.random()
        found = [look.deed.starts for look in watcher(made).listening()]
        self.assertAlmostEqual(found[0], 0.15 + 0.35 * chance.random())
        self.assertTrue(10 > max(found) > 4)

    def test_it_does_not_look_at_a_voice_off_screen(self) -> None:
        made = spoken(
            scenery(
                character(), character(id="ann", character="ann"), windows={1: (0, 50)}, timed=LONG
            ),
            Speech("ann", 10, 30),
        )
        self.assertEqual(list(watcher(made).listening()), [])


class FollowingTest(LookCase):
    def following(self, *elements: dict[str, Any], **fields: Any) -> list[Look]:
        return list(watcher(scenery(*elements, timed=LONG, **fields)).following())

    def test_it_looks_at_who_walks_by_once_for_each_way(self) -> None:
        made = scenery(
            character(x=0.5),
            character(
                {"after": 5, "go": {"x": 0.7}},
                {"after": 20, "action": "wave"},
                {"after": 30, "go": {"x": 0.6}},
                id="ann",
                x=0.6,
            ),
            timed=LONG,
        )
        chance = drawn("0/following")
        expected = []
        walks = [cue.starts for cue in made.performer(1).plan.cues if cue.motion.speed > 0]
        self.assertEqual(len(walks), 2)
        for starts in walks:
            delay, lasts = 0.15 + 0.35 * chance.random(), 1 + 1.5 * chance.random()
            expected.append(Look(Deed(starts + delay, lasts, "looks at ann", "ann moves"), 1))
        self.assert_looks(list(watcher(made).following()), expected)

    def test_it_waits_until_they_are_near_and_on_screen(self) -> None:
        walks = character({"after": 5, "go": {"x": 0.5}}, id="ann", x=-1)
        made = scenery(character({"face": "left"}, x=0.6), walks, timed=LONG)
        found = watcher(made)
        (look,) = found.following()
        starts = look.deed.starts
        self.assertGreater(starts, 6)
        self.assertTrue(found.near(1, starts))
        self.assertFalse(found.near(1, starts - 0.25))
        self.assertAlmostEqual(
            math.dist(found.spot(0, starts), found.spot(1, starts)), 3, delta=0.4
        )
        delay = 0.15 + 0.35 * drawn("0/following").random()
        (walk,) = [cue for cue in made.performer(1).plan.cues if cue.motion.speed > 0]
        steps = (starts - walk.starts - delay) / 0.25
        self.assertAlmostEqual(steps, round(steps))
        self.assertEqual(self.following(character({"face": "right"}, x=0.6), walks), [])
        late = self.following(character({"face": "left"}, x=0.6), walks, windows={0: (200, 3000)})
        self.assertEqual(late, [])

    def test_times_count_from_when_it_comes_on_screen(self) -> None:
        elements = character(x=0.4), character({"after": 5, "go": {"x": 0.6}}, id="ann", x=0.5)
        (early,) = self.following(*elements)
        (later,) = self.following(*elements, windows={0: (30, 3000), 1: (10, 3000)})
        self.assertAlmostEqual(later.deed.starts, early.deed.starts - 3)
        far = character({"after": 5, "go": {"x": 0.8}}, id="ann", x=0.5)
        (gone,) = self.following(elements[0], far, windows={0: (70, 3000)})
        self.assertTrue(0 <= gone.deed.starts < 0.25)
        self.assertEqual(self.following(*elements, windows={0: (0, 45)}), [])

    def test_near_is_up_to_three_metres(self) -> None:
        for across, expected in ((1.5, True), (1.51, False)):
            with self.subTest(across=across):
                made = scenery(
                    character(across=-1.5), character(id="ann", across=across), timed=LONG
                )
                self.assertEqual(watcher(made).near(1, 5), expected)

    def test_nobody_follows_what_stands_far_away_or_itself(self) -> None:
        self.assertEqual(self.following(character({"after": 5, "go": {"x": 0.9}}), character()), [])
        self.assertEqual(
            self.following(character(depth=8), character({"after": 5, "go": {"x": 0.6}}, id="ann")),
            [],
        )


class WanderingTest(LookCase):
    def expected(self, found: Watcher, name: str, until: float) -> list[Look]:
        """Returns the glances at nothing in particular as the documentation has them."""
        glances = situation(LIBRARY, TWO_LEGGED, name).glances
        chance, looks = drawn(f"{found.number}/wandering"), []
        time = (0.5 + chance.random()) * glances.every
        while time < until:
            others = found.others(time)
            lasts, sign = 0.7 + 1.5 * chance.random(), 1 if chance.random() < 0.5 else -1
            aside, up = 25 + 45 * chance.random(), -0.6 + 1.6 * chance.random()
            before, other = -20 + 40 * chance.random(), chance.random()
            kind = chance.choices(
                ("viewer", "others", "around", "ground"),
                (
                    glances.viewer,
                    glances.others if others else 0,
                    glances.around,
                    glances.ground,
                ),
            )[0]
            if kind == "others":
                number = others[int(other * len(others))]
                name = found.scenery.label(number)
                looks.append(Look(Deed(time, lasts, f"looks at {name}", None), number))
            else:
                does, toward = {
                    "viewer": ("looks at the viewer", "viewer"),
                    "around": ("looks around", found.beside(time, sign * aside, 4, up)),
                    "ground": ("looks at the ground", found.beside(time, before, 0.9, -0.8)),
                }[kind]
                looks.append(Look(Deed(time, lasts, does, None), toward))
            time += (0.5 + chance.random()) * glances.every
        return looks

    def test_it_glances_as_its_situation_says(self) -> None:
        elements = character(x=0.3), character(id="ann", x=0.5), character(id="ben", x=0.7)
        for name in ("calm", "unwell"):
            with self.subTest(name=name):
                made = scenery(*elements, timed=LONG, situations=[{"holds": [name]}])
                found = watcher(made)
                glances = list(found.wandering())
                self.assert_looks(glances, self.expected(found, name, 300))
                wanted = {"looks at ann", "looks at ben", "looks around", "looks at the ground"}
                viewer = {"looks at the viewer"} if name == "calm" else set()
                self.assertEqual({look.deed.does for look in glances}, wanted | viewer)

    def test_the_first_pause_is_that_of_the_situation_at_the_start(self) -> None:
        changed = [{"after": 0.5, "holds": ["dark"]}]
        first, *_ = watcher(scenery(character(), timed=LONG, situations=changed)).wandering()
        expected = (0.5 + drawn("0/wandering").random()) * 5
        self.assertAlmostEqual(first.deed.starts, expected)

    def test_alone_it_never_looks_for_the_others(self) -> None:
        found = watcher(scenery(character(), timed=LONG, windows={0: (1000, 3000)}))
        glances = list(found.wandering())
        self.assert_looks(glances, self.expected(found, "calm", 200))
        self.assertNotIn("looks at max", {look.deed.does for look in glances})

    def test_a_companion_looks_for_whom_it_follows_as_their_situation_has_it(self) -> None:
        asked: list[dict[str, float]] = []

        def picked(_: random.Random, shares: dict[str, float]) -> str:
            asked.append(shares)
            return "leader" if "leader" in shares else "around"

        follow = {"after": 100, "follow": {"who": "max", "distance": 1}}
        made = scenery(
            dog(follow, id="rex"),
            character(id="ann", x=0.7),
            character(x=0.4),
            timed=LONG,
            windows={0: (100, 3000), 2: (0, 2000)},
            situations=[{"after": 150, "holds": ["unwell"], "who": ["max"]}],
        )
        found = watcher(made)
        with mock.patch("animonio.stages.compose.acting.lively.looks.pick", picked):
            glances = list(found.wandering())
        share = situation(LIBRARY, FOUR_LEGGED, "calm").glances.others
        for look, shares in zip(glances, asked, strict=True):
            time = look.deed.starts + 10
            expected = None if time < 100 or time >= 200 else share * (1 if time < 150 else 3)
            with self.subTest(time=time):
                self.assertEqual(shares.get("leader"), expected)
                self.assertEqual(look.toward == 2, expected is not None)
        self.assertGreater(len([shares for shares in asked if "leader" in shares]), 10)


class LooksTest(LookCase):
    def looks(self, made: Scenery, number: int = 0) -> list[Look]:
        return looks(made, number, {one: made.performer(one).plan for one in made.roles})

    def test_no_look_meets_another_or_the_acts_and_all_are_within_the_neck(self) -> None:
        acts = [
            {"after": 50, "look": "viewer"},
            {"after": 100, "look": "ahead"},
            {"after": 150, "action": "wave"},
            {"after": 200, "face": "right"},
        ]
        made = spoken(
            scenery(
                character(*acts, lively=1, x=0.4),
                character({"after": 20, "go": {"x": 0.7}}, id="ann", character="ann", x=0.6),
                timed=LONG,
                sounds=[{"asset": "bang", "after": 30, "gain": 1}],
            ),
            Speech("ann", 60, 70),
            Speech("ann", 120, 140),
        )
        found, plans = self.looks(made), watcher(made)
        self.assertGreater(len(found), 25)
        taken = blocked(made.roles[0], made.performer(0).plan)
        times = spans(found)
        self.assertEqual(times, sorted(times))
        for index, (starts, ends) in enumerate(times):
            self.assertTrue(plans.sees(found[index].toward, starts))
            for begins, over in (*taken, *times[:index]):
                self.assertTrue(ends + 0.2 <= begins or over + 0.2 <= starts)
        because = {look.deed.because for look in found}
        self.assertEqual(because, {None, "ann speaks", "ann moves", "sound bang"})

    def test_a_reaction_comes_before_a_speaker_and_a_speaker_before_a_glance(self) -> None:
        made = spoken(
            scenery(
                character(lively=1),
                character(id="ann", character="ann", x=0.7),
                timed=LONG,
                sounds=[{"asset": "bang", "after": 10.1, "gain": 1}],
            ),
            Speech("ann", 10, 290),
        )
        found = self.looks(made)
        listened = [look for look in found if look.deed.because == "ann speaks"]
        self.assertEqual(
            [look.deed.does for look in found if 10 <= look.deed.starts < 11],
            ["looks where the sound came from"],
        )
        every, taken = watcher(made), blocked(made.roles[0], made.performer(0).plan)
        self.assertEqual(listened, free(list(every.listening())[1:], taken))
        self.assertLess(len(found) - len(listened), len(list(every.wandering())) / 2)

    def test_less_lively_is_fewer_glances_and_none_is_none(self) -> None:
        counts = [
            len(self.looks(scenery(character(lively=lively), timed=LONG))) for lively in (1, 0.5, 0)
        ]
        self.assertAlmostEqual(counts[1] / counts[0], 0.5, delta=0.2)
        self.assertEqual(counts[2], 0)

    def test_the_chances_say_which_of_the_glances_it_leaves_out(self) -> None:
        made = scenery(character(lively=0.5), timed=LONG)
        chance = drawn("0/looks")
        every = [look for look in watcher(made).wandering() if chance.random() < 0.5]
        taken = blocked(made.roles[0], made.performer(0).plan)
        self.assertTrue(taken)
        self.assertEqual(self.looks(made), free(every, taken))

    def test_nothing_starts_before_it_comes_or_after_it_has_left(self) -> None:
        made = spoken(
            scenery(
                character(lively=1),
                character(id="ann", character="ann", x=0.7),
                windows={0: (120, 200)},
                timed=LONG,
            ),
            Speech("ann", 10, 30),
        )
        found = self.looks(made)
        self.assertTrue(found)
        for look in found:
            self.assertTrue(0 <= look.deed.starts < 8)
