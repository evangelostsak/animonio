import math
import random
from dataclasses import replace
from itertools import pairwise
from typing import Any

from animonio.character.figure.action.motion import Track, motion, varied
from animonio.character.figure.contract import BONES, FOUR_LEGGED, TWO_LEGGED
from animonio.stages.compose.acting.lively.files import movement, situation
from animonio.stages.compose.acting.lively.moves import (
    Move,
    idle_spans,
    moves,
    pick,
    shown,
    small,
)
from animonio.stages.timeline.layout import LineTime, SceneTime
from tests.unit.character.figure.action.bodies import HANDS
from tests.unit.character.figure.action.test_rig import CloseTest
from tests.unit.stages.compose.acting.lively.roles import (
    DOG,
    DUMMY,
    LIBRARY,
    character,
    dog,
    scenery,
)

LONG = SceneTime("walk", 0, 3000, (LineTime("l01", 100, 110),))
PERSON, ANIMAL = DUMMY.skeleton, DOG.skeleton


def own(*acts: dict[str, Any], lively: float = 1, **fields: Any) -> list[Move]:
    """Returns what a character that is alone does on its own, in five minutes when not said."""
    made = scenery(character(*acts, lively=lively), **{"timed": LONG} | fields)
    _, found, _ = made.performances[0]
    return found


def kinds(found: list[Move]) -> list[str]:
    return [move.deed.does for move in found]


class SmallTest(CloseTest):
    def test_a_movement_holds_the_arm_that_it_lifts_and_the_head(self) -> None:
        for name, swapped, sides in (
            ("scratch-head", False, ("right",)),
            ("scratch-head", True, ("left",)),
            ("rub-arms", False, ("left", "right")),
            ("shift-weight", False, ()),
        ):
            with self.subTest(name=name, swapped=swapped):
                made = varied(
                    motion(movement(name, TWO_LEGGED, LIBRARY), HANDS), 1, 1, swapped=swapped
                )
                found = small(made, PERSON)
                self.assertEqual(found.turns, made.turns)
                arms = {
                    f"{side}{part}"
                    for side in sides
                    for part in (
                        *("Shoulder", "UpperArm", "LowerArm", "Hand", "Thumb"),
                        *("Index1", "Index2", "Middle1", "Middle2", "Little1", "Little2"),
                    )
                }
                head = {"neck", "head"} if sides else set()
                self.assertEqual(set(BONES) - found.loose, arms | head)

    def test_an_arm_counts_as_lifted_only_beyond_15_degrees(self) -> None:
        made = motion(movement("shift-weight", TWO_LEGGED, LIBRARY), HANDS)
        for lift, held in ((15, False), (15.5, True)):
            with self.subTest(lift=lift):
                track = Track(((0, -5), (1, lift - 5)), (0, 0))
                turned = replace(made, turns=made.turns | {("leftUpperArm", "x"): track})
                self.assertEqual("leftHand" not in small(turned, PERSON).loose, held)

    def test_an_arm_that_a_movement_does_not_name_is_left_to_the_situation(self) -> None:
        made = replace(motion(movement("shift-weight", TWO_LEGGED, LIBRARY), HANDS), turns={})
        self.assertEqual(small(made, PERSON).loose, set(BONES))
        aside = {("rightUpperArm", "z"): Track(((0, 0), (1, 40)), (0, 0))}
        found = small(replace(made, turns=aside), PERSON).loose
        self.assertEqual({"rightHand", "leftHand", "head"} & found, {"leftHand"})

    def test_an_animal_holds_the_head_that_it_moves_and_nothing_else(self) -> None:
        for name, held in (("head-tilt", {"neck", "head"}), ("ear-flick", set())):
            with self.subTest(name=name):
                made = motion(movement(name, FOUR_LEGGED, LIBRARY), {})
                found = small(made, ANIMAL)
                self.assertEqual(found.turns, made.turns)
                self.assertEqual(set(ANIMAL.bones) - found.loose, held)
        for bone, holds in (("neck", True), ("head", True), ("chest", False)):
            with self.subTest(bone=bone):
                track = Track(((0, -5), (1, 11)), (0, 0))
                nods = replace(motion(movement("ear-flick", FOUR_LEGGED, LIBRARY), {}), turns={})
                found = small(replace(nods, turns={(bone, "z"): track}), ANIMAL)
                self.assertEqual("head" not in found.loose, holds)


class IdleSpansTest(CloseTest):
    def test_nothing_is_asked_from_when_it_has_come_to_rest_until_the_next_action(self) -> None:
        made = scenery(character({"after": 5, "action": "wave"}), timed=LONG)
        plan = made.performer(0).plan
        first, wave, last = plan.cues
        self.assertGreater(last.blend, 0)
        self.assertEqual(
            idle_spans(plan, first.motion),
            [(first.starts + first.blend, wave.starts), (last.starts + last.blend, math.inf)],
        )


class PickTest(CloseTest):
    def test_a_name_is_picked_as_often_as_its_share_says(self) -> None:
        chance = random.Random(1)  # noqa: S311
        found = [pick(chance, {"a": 3, "b": 0, "c": 1}) for _ in range(4000)]
        self.assertNotIn("b", found)
        self.assertAlmostEqual(found.count("a") / 4000, 0.75, delta=0.03)


class MovesTest(CloseTest):
    def test_five_minutes_never_repeat_a_movement_as_a_loop(self) -> None:
        found = own()
        self.assertGreater(len(found), 25)
        named = kinds(found)
        self.assertEqual(
            set(named),
            {f"plays {kind}" for kind in situation(LIBRARY, TWO_LEGGED, "calm").movements.kinds},
        )
        for before, after in pairwise(named):
            self.assertNotEqual(before, after)
        starts = [move.deed.starts for move in found]
        self.assertEqual(starts, sorted(starts))
        pauses = [round(after - before, 2) for before, after in pairwise(starts)]
        self.assertGreater(len(set(pauses)), 0.9 * len(pauses))
        lengths = {round(move.deed.lasts, 3) for move in found}
        self.assertEqual(len(lengths), len(found))
        tops = {
            round(
                max(abs(value) for track in move.motion.turns.values() for _, value in track.keys),
                3,
            )
            for move in found
        }
        self.assertGreater(len(tops), len(found) / 2)
        for size in range(3, 9):
            runs = [
                tuple(zip(named[at : at + size], pauses[at : at + size], strict=False))
                for at in range(len(named) - size)
            ]
            self.assertEqual(len(set(runs)), len(runs))

    def test_a_movement_is_the_one_of_the_library_at_its_own_pace_size_and_side(self) -> None:
        chance = random.Random("7/walk/0/moves")  # noqa: S311
        calm = situation(LIBRARY, TWO_LEGGED, "calm").movements
        time, last, expected = (0.5 + chance.random()) * 8, "", []
        while time < 300:
            others = {name: share for name, share in calm.kinds.items() if name != last}
            (last,) = chance.choices(list(others), list(others.values()))
            pace, size = 0.85 + 0.35 * chance.random(), 0.88 + 0.12 * chance.random()
            swapped = chance.random() < 0.5
            chance.random()
            plain = motion(movement(last, TWO_LEGGED, LIBRARY), DUMMY.definition.hands)
            made = varied(plain, pace, size, swapped=swapped)
            expected.append((time, f"plays {last}", small(made, PERSON)))
            time += (0.5 + chance.random()) * 8
        found = own()
        listed = [(move.deed.starts, move.deed.does, move.motion) for move in found]
        self.assertGreater(len(listed), 0.75 * len(expected))
        for one in listed:
            self.assertIn(one, expected)
        self.assertEqual({move.deed.because for move in found}, {None})
        for move in found:
            self.assertEqual(move.deed.lasts, move.motion.length)

    def test_a_movement_only_fills_the_time_in_which_nothing_is_asked(self) -> None:
        acts = [{"after": 20 * number, "action": "wave"} for number in range(1, 15)]
        made = scenery(character(*acts, lively=1), timed=LONG)
        performer, found, _ = made.performances[0]
        self.assertGreater(len(found), 10)
        asked = [(cue.starts, ends) for cue, ends in shown(performer.plan) if not cue.motion.loose]
        self.assertEqual(len(asked), 14)
        for move in found:
            for starts, ends in asked:
                self.assertTrue(
                    move.deed.ends + 0.4 <= starts or ends <= move.deed.starts, move.deed
                )
        for number, move in enumerate(found[1:]):
            self.assertGreaterEqual(move.deed.starts, found[number].deed.ends + 0.4)
        self.assertLess(found[-1].deed.starts, 300)
        self.assertEqual(shown(performer.plan)[-1][1], math.inf)

    def test_less_lively_is_less_and_none_is_none(self) -> None:
        counts = [len(own(lively=lively)) for lively in (1, 0.5, 0)]
        self.assertEqual(counts[2], 0)
        self.assertAlmostEqual(counts[1] / counts[0], 0.5, delta=0.2)

    def test_the_situation_says_which_and_how_often(self) -> None:
        settings = [{"holds": ["joyful"]}, {"after": 150, "holds": ["tired"]}]
        found = own(situations=settings)
        for name, first, last in (("joyful", 0, 150), ("tired", 150, 300)):
            during = [move for move in found if first <= move.deed.starts < last]
            wanted = situation(LIBRARY, TWO_LEGGED, name).movements
            self.assertLessEqual(set(kinds(during)), {f"plays {kind}" for kind in wanted.kinds})
            self.assertAlmostEqual(len(during), 150 / wanted.every, delta=9)

    def test_the_first_pause_is_that_of_the_situation_at_the_start(self) -> None:
        chance = random.Random("7/walk/0/moves")  # noqa: S311
        first, *_ = own(situations=[{"after": 0.5, "holds": ["joyful"]}])
        self.assertAlmostEqual(first.deed.starts, (0.5 + chance.random()) * 8)

    def test_a_character_starts_at_a_sound_and_more_at_a_loud_one(self) -> None:
        sounds = [
            {"asset": "bang", "after": 100, "gain": 1.0},
            {"asset": "knock", "after": 150, "gain": 0.5},
            {"asset": "tick", "after": 200, "gain": 0.2},
        ]
        found = own(sounds=sounds, lively=1, situations=[{"holds": ["calm"]}])
        starts = [move for move in found if move.deed.does == "plays startle"]
        self.assertEqual([move.deed.because for move in starts], ["sound bang", "sound knock"])
        for move, heard in zip(starts, (100, 150), strict=True):
            self.assertTrue(heard + 0.2 <= move.deed.starts <= heard + 0.5)
        startle = motion(movement("startle", TWO_LEGGED, LIBRARY), DUMMY.definition.hands)
        self.assertEqual(starts[0].motion, small(varied(startle, 1, 1), PERSON))
        self.assertEqual(starts[1].motion, small(varied(startle, 1, 0.5), PERSON))
        named = [move.deed.starts for move in found]
        self.assertEqual(named, sorted(named))

    def test_a_reaction_of_a_quarter_is_the_least_that_moves_the_body(self) -> None:
        for gain, count in ((0.25, 1), (0.24, 0)):
            with self.subTest(gain=gain):
                found = own(sounds=[{"asset": "knock", "after": 100, "gain": gain}])
                self.assertEqual(kinds(found).count("plays startle"), count)

    def test_a_start_that_would_not_fit_is_left_out(self) -> None:
        sounds = [{"asset": "bang", "after": 100, "gain": 1}, {"asset": "boom", "after": 100.5}]
        found = own({"after": 40, "action": "wave"}, sounds=sounds)
        self.assertEqual(kinds(found).count("plays startle"), 1)
        busy = own({"after": 99.5, "action": "celebrate"}, sounds=sounds[:1])
        self.assertNotIn("plays startle", kinds(busy))

    def test_somebody_who_acts_does_not_startle_anybody(self) -> None:
        made = scenery(
            character(lively=1),
            character({"after": 50, "action": "celebrate"}, id="ann"),
            timed=LONG,
        )
        self.assertEqual([one.heard for one in made.reactions(0)], [False])
        self.assertNotIn("plays startle", kinds(made.performances[0][1]))

    def test_an_animal_makes_its_own_small_movements(self) -> None:
        made = scenery(dog(lively=1), timed=LONG)
        _, found, _ = made.performances[0]
        wanted = situation(LIBRARY, FOUR_LEGGED, "calm").movements.kinds
        self.assertEqual(set(kinds(found)), {f"plays {kind}" for kind in wanted})
        self.assertLessEqual(
            {bone for move in found for bone in move.motion.loose}, {*ANIMAL.bones}
        )

    def test_an_animal_tilts_its_head_at_what_somebody_does(self) -> None:
        acts = [{"after": 20 * number, "action": "wave"} for number in range(1, 15)]
        made = scenery(dog(lively=1), character(*acts, id="ann"), timed=LONG)
        found = [move for move in made.performances[0][1] if move.deed.does == "plays head-tilt"]
        answers = [move for move in found if move.deed.because is not None]
        self.assertGreater(len(answers), 5)
        self.assertEqual({move.deed.because for move in answers}, {"ann plays wave"})
        plain = motion(movement("head-tilt", FOUR_LEGGED, LIBRARY), {})
        sides = [small(varied(plain, 1, 1, swapped=swapped), ANIMAL) for swapped in (False, True)]
        self.assertEqual([side in [move.motion for move in answers] for side in sides], [True] * 2)
        self.assertEqual([move for move in answers if move.motion not in sides], [])

    def test_an_animal_starts_at_a_sound_and_does_not_tilt_its_head(self) -> None:
        sounds = [
            {"asset": "bang", "after": 100, "gain": 1.0},
            {"asset": "tick", "after": 200, "gain": 0.2},
        ]
        made = scenery(dog(lively=1), timed=LONG, sounds=sounds)
        because = [
            (move.deed.does, move.motion)
            for move in made.performances[0][1]
            if move.deed.because is not None
        ]
        startle = small(motion(movement("startle", FOUR_LEGGED, LIBRARY), {}), ANIMAL)
        self.assertEqual(because, [("plays startle", startle)])

    def test_nothing_starts_after_the_character_has_left(self) -> None:
        made = scenery(character(lively=1), timed=LONG, windows={0: (1000, 1400)})
        performer, found, _ = made.performances[0]
        self.assertTrue(found)
        self.assertLess(max(move.deed.starts for move in found), 40)
        self.assertGreater(max(move.deed.starts for move in found), 20)
        own = [
            cue.starts for cue in performer.plan.cues if cue.motion in [one.motion for one in found]
        ]
        self.assertEqual(own, [move.deed.starts for move in found])

    def test_a_situation_with_one_kind_repeats_it(self) -> None:
        role = scenery(character(lively=1), timed=LONG).roles[0]
        only = situation(LIBRARY, TWO_LEGGED, "calm").model_copy(
            update={
                "movements": situation(LIBRARY, TWO_LEGGED, "calm").movements.model_copy(
                    update={"kinds": {"bounce": 1}}
                )
            }
        )
        bearing = scenery(character(lively=1), timed=LONG).bearings[0]
        alone = type(bearing)([(-math.inf, only)], 1, bearing.phases)
        found = moves(role, alone, [(0, math.inf)], [], random.Random(3))  # noqa: S311
        self.assertGreater(len(found), 20)
        self.assertEqual(set(kinds(found)), {"plays bounce"})
