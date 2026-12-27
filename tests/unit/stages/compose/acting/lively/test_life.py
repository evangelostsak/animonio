import math
import random
from unittest import mock

from animonio.spec.models import Scene
from animonio.stages.compose.acting.lively.life import (
    Deed,
    Life,
    Reaction,
    Speech,
    clear,
    inside,
    later,
    life,
    likely,
    surprised,
    within,
)
from animonio.stages.compose.inputs import ComposeError
from tests.unit.character.figure.action.test_rig import CloseTest
from tests.unit.stages.compose.acting.lively.roles import FPS, TIMED


def scene(**fields: object) -> Scene:
    lines = [
        {"id": "l01", "voice": "narrator", "text": "Hi."},
        {"id": "l02", "speaker": "max", "text": "Hi."},
    ]
    return Scene.model_validate({"id": "walk", "lines": lines} | fields)


def reaction(starts: float, strength: float) -> Reaction:
    return Reaction(starts, strength, heard=True, toward=(1, 0, 0), because="sound bang")


class LifeTest(CloseTest):
    def life(self, **fields: object) -> Life:
        return life(7, scene(**fields), TIMED, FPS)

    def test_situations_start_with_the_scene_a_line_or_seconds_after_them(self) -> None:
        found = self.life(
            situations=[
                {"line": "l02", "after": 0.5, "holds": ["tired"]},
                {"holds": ["cold", "dark"]},
                {"after": 1, "holds": ["calm"]},
            ]
        )
        self.assertEqual(
            [(starts, setting.holds) for starts, setting in found.settings],
            [(10, ["cold", "dark"]), (11, ["calm"]), (13.5, ["tired"])],
        )

    def test_situations_that_start_together_stay_in_the_order_of_the_scene(self) -> None:
        found = self.life(situations=[{"holds": ["tired"]}, {"holds": ["calm"]}])
        self.assertEqual([setting.holds for _, setting in found.settings], [["tired"], ["calm"]])

    def test_a_situation_after_the_end_of_the_scene_is_reported(self) -> None:
        self.assertEqual(len(self.life(situations=[{"after": 5.9, "holds": ["calm"]}]).settings), 1)
        for after, late in ((6, "0.00"), (7.25, "1.25")):
            with self.subTest(after=after), self.assertRaises(ComposeError) as caught:
                self.life(situations=[{"holds": ["calm"]}, {"after": after, "holds": ["calm"]}])
            self.assertEqual(
                str(caught.exception),
                f"scene walk: situations[1].after: starts {late} s after the scene has ended",
            )

    def test_a_sound_comes_from_a_place_beside_the_scene(self) -> None:
        sounds = [
            {"asset": "bark", "line": "l01", "after": 0.25, "gain": 0.75},
            {"asset": "bang", "gain": 1},
        ]
        found = self.life(sounds=sounds).sounds
        self.assertEqual(
            [(sound.starts, sound.gain, sound.asset) for sound in found],
            [(11.25, 0.75, "bark"), (10, 1, "bang")],
        )
        chance = random.Random("7/walk/sounds")  # noqa: S311
        for sound in found:
            side, away, deep = chance.choice((-1, 1)), chance.random(), chance.random()
            self.assert_close(sound.place, (side * (2 + 3 * away), 0, -3 + 4 * deep))
        many = self.life(sounds=[{"asset": "bark"}] * 40).sounds
        sides = {math.copysign(1, sound.place[0]) for sound in many}
        self.assertEqual(sides, {-1, 1})

    def test_only_characters_speak_and_not_the_narrator(self) -> None:
        self.assertEqual(self.life().speeches, [Speech("max", 13, 15)])

    def test_every_character_has_its_own_chances_in_every_scene_and_project(self) -> None:
        first = self.life().chance(2, "moves")
        self.assertEqual(first.random(), random.Random("7/walk/2/moves").random())  # noqa: S311
        others = (
            self.life().chance(1, "moves"),
            self.life().chance(2, "looks"),
            life(8, scene(), TIMED, FPS).chance(2, "moves"),
            life(7, scene(id="run"), TIMED, FPS).chance(2, "moves"),
        )
        again = self.life().chance(2, "moves").random()
        for other in others:
            self.assertNotEqual(other.random(), again)


class ReactionTest(CloseTest):
    def test_a_stronger_reaction_lasts_longer_and_shows_more(self) -> None:
        for strength, most in ((0.25, 0.25), (1, 1), (2, 1)):
            with self.subTest(strength=strength):
                found = reaction(3, strength)
                self.assertAlmostEqual(found.lasts, 0.62 + strength)
                over = 3 + found.lasts
                for time, part in (
                    (2.9, 0),
                    (3, 0),
                    (3.06, most / 2),
                    (3.12, most),
                    (over, most),
                    (over + 0.3, most / 2),
                    (over + 0.6, 0),
                    (over + 5, 0),
                ):
                    self.assertAlmostEqual(found.shows(time), part, msg=str(time))

    def test_a_surprise_takes_the_place_of_the_feeling_while_it_shows(self) -> None:
        face = {"mouth/sad": 0.5, "eyes/wide": 0.4}
        self.assertEqual(surprised(face, [reaction(3, 1)], 2), face)
        self.assertEqual(surprised({}, [], 2), {})
        halfway = surprised(face, [reaction(3, 1)], 3.06)
        self.assertEqual(list(halfway), ["mouth/sad", "eyes/wide", "brows/surprised"])
        self.assert_close(list(halfway.values()), (0.25, 0.7, 0.5))
        both = surprised(face, [reaction(3, 0.5), reaction(3.06, 1)], 3.12)
        self.assert_close(list(both.values()), (0.125, 0.85, 0.75))
        self.assertEqual(face, {"mouth/sad": 0.5, "eyes/wide": 0.4})


class LikelyTest(CloseTest):
    def test_it_happens_in_as_many_cases_as_said(self) -> None:
        chance = mock.create_autospec(random.Random, instance=True)
        chance.random.return_value = 0.5
        for part, expected in ((0, False), (0.5, False), (0.51, True), (1, True)):
            with self.subTest(part=part):
                self.assertEqual(likely(chance, part), expected)
        chance.random.return_value = 0.0
        self.assertFalse(likely(chance, 0))


class WithinTest(CloseTest):
    def test_the_start_belongs_to_it_and_the_end_does_not(self) -> None:
        for time, expected in ((-0.1, False), (0, True), (2.9, True), (3, False), (4, False)):
            with self.subTest(time=time):
                self.assertEqual(within(time, 3), expected)

    def test_a_pause_comes_after_a_time(self) -> None:
        self.assertEqual(later(2, 0.5), 2.5)

    def test_a_deed_lies_in_a_span_that_ends_long_enough_after_it(self) -> None:
        for starts, lasts, expected in (
            (1.5, 1, False),
            (2, 2.5, True),
            (3, 1.5, True),
            (3, 1.75, False),
            (4.75, 0, False),
        ):
            with self.subTest(starts=starts, lasts=lasts):
                deed = Deed(starts, lasts, "waits", None)
                self.assertEqual(inside(deed, (2, 5), 0.5), expected)


class ClearTest(CloseTest):
    def test_a_deed_keeps_its_distance_from_what_is_taken(self) -> None:
        taken = [(2, 3), (6, math.inf)]
        for starts, lasts, expected in (
            (0, 1.5, True),
            (0, 1.6, False),
            (2.2, 0.1, False),
            (3.4, 0.5, False),
            (3.5, 2, True),
            (3.5, 2.1, False),
            (9, 1, False),
        ):
            with self.subTest(starts=starts, lasts=lasts):
                self.assertEqual(clear(Deed(starts, lasts, "waits", None), taken, 0.5), expected)
        self.assertTrue(clear(Deed(0, 1, "waits", None), [], 0.5))
        self.assertEqual(Deed(2, 1.5, "waits", None).ends, 3.5)
