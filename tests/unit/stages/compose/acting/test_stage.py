import json
import math
from dataclasses import replace
from typing import Any

import numpy as np

from animonio.character.figure.action.play import Posed, Shown
from animonio.character.figure.contract import BONES, SHAPES, Turn
from animonio.character.figure.files import read_model
from animonio.stages.compose.acting.camera import Filmed, check, path
from animonio.stages.compose.acting.direct import Scenery
from animonio.stages.compose.acting.gaze import Head, carried
from animonio.stages.compose.acting.space import VIEW
from animonio.stages.compose.acting.stage import (
    Played,
    entrance,
    filmed_stage,
    held,
    member,
    play,
    reach,
    rounded,
    stage,
    still,
)
from animonio.stages.compose.inputs import ComposeError
from animonio.stages.compose.schedule import Schedule
from animonio.stages.compose.tracks import Keys, Spoken, Video, at, motion
from animonio.stages.timeline.layout import LineTime, SceneTime
from tests.unit.character.figure.action.bodies import given
from tests.unit.character.figure.action.test_rig import CloseTest
from tests.unit.stages.compose.acting.lively.roles import (
    DOG,
    DUMMY,
    SPACE,
    character,
    dog,
    filmed,
    scenery,
)

STILL: Turn = (0, 0, 0, 0)
GROUPS = ["arms", "body", "hands", "legs", "shirt", "shorts", "watch"]
FRAMES = range(100, 400)


def standing(x: float, z: float) -> Shown:
    return Shown((x, z), 0, Posed((0, 0, 0), dict.fromkeys(BONES, STILL)))


def acted(made: Scenery, number: int = 0) -> dict[str, Any]:
    cast = {other: play(made, other) for other in made.roles}
    found: dict[str, Any] = json.loads(json.dumps(member(made, number, cast, still)))
    return found


class PlayedTest(CloseTest):
    def test_values_are_rounded_and_never_minus_zero(self) -> None:
        found = rounded([1.23456, -0.00001, 2], 4)
        self.assertEqual(found, [1.2346, 0, 2])
        self.assertEqual(math.copysign(1, found[1]), 1)

    def test_a_character_is_played_in_every_frame_that_shows_it(self) -> None:
        made = scenery(character({"go": {"x": 0.8}}), windows={0: (105, 130)})
        played = play(made, 0)
        performer = made.performer(0)
        self.assertEqual((played.role, len(played.shown)), (made.roles[0], 25))
        self.assertEqual(played.aims, performer.plan.aims)
        self.assertEqual(played.shown[13], performer.at(1.3))
        expected = carried(DUMMY.skeleton, read_model(DUMMY.model).bones, played.shown[13])
        self.assertEqual(played.heads[13].place, expected.place)
        boxes = read_model(DUMMY.model).boxes
        self.assertEqual(played.height, max(boxes[group].high[1] for group in GROUPS))
        self.assertAlmostEqual(
            played.hair, played.height - read_model(DUMMY.model).bones["head"][1]
        )

    def test_an_animal_reaches_from_its_tail_to_its_nose(self) -> None:
        made = scenery(dog(), character(), windows={0: (105, 107), 1: (105, 107)})
        played = play(made, 0)
        boxes = read_model(DOG.model).boxes
        worn = [boxes[group] for group in DOG.wardrobe.worn("light", None)]
        half = boxes["body"].high[0]
        self.assert_close(
            given(played.ends),
            (min(box.low[2] for box in worn) + half, max(box.high[2] for box in worn) - half),
        )
        self.assertIs(played.heads[0].skeleton, DOG.skeleton)
        self.assertAlmostEqual(played.height, max(box.high[1] for box in worn))
        self.assertAlmostEqual(played.hair, played.height - read_model(DOG.model).bones["head"][1])
        self.assertIsNone(play(made, 1).ends)

    def test_the_head_is_where_it_was_first_or_last_outside_the_window(self) -> None:
        role = scenery(character(), windows={0: (105, 108)}).roles[0]
        heads = tuple(Head(DUMMY.skeleton, (number, 0, 0), np.eye(3)) for number in range(3))
        played = Played(role, (), (), heads, 1.2, 0.3)
        for time, number in ((0, 0), (10.5, 0), (10.62, 1), (10.68, 2), (10.7, 2), (99, 2)):
            with self.subTest(time=time):
                self.assertEqual(played.head(time), (number, 0, 0))


class HandTest(CloseTest):
    def test_a_hand_shape_takes_over_from_the_action_and_gives_the_hand_back(self) -> None:
        made = scenery(
            character(
                {"hands": {"left": "gripping"}},
                {"after": 2, "hands": {"left": None, "right": "pointing"}},
            ),
            windows={0: (105, 160)},
        )
        hands = DUMMY.definition.hands
        fingers: Turn = (0, 0, -4, 0)
        turns: dict[str, Turn] = dict.fromkeys(BONES, STILL) | {"leftMiddle1": fingers}
        gripping, pointing = -hands["gripping"].middle, hands["pointing"].middle
        for time, left, right in (
            (0, gripping, 0),
            (1.5, gripping, 0),
            (1.625, (gripping - 4) / 2, pointing / 2),
            (1.75, -4, pointing),
            (3, -4, pointing),
        ):
            with self.subTest(time=time):
                found = held(made.roles[0], turns, time)
                self.assert_close(found["leftMiddle1"], (0, 0, left, 0))
                self.assert_close(found["rightMiddle1"], (0, 0, right, 0))
                self.assertEqual(found["leftUpperArm"], STILL)
        self.assertEqual(turns["leftMiddle1"], fingers)

    def test_a_hand_shape_soon_after_the_start_is_not_there_before(self) -> None:
        made = scenery(character({"after": 0.5, "hands": {"left": "gripping"}}))
        turns: dict[str, Turn] = dict.fromkeys(BONES, STILL)
        self.assertEqual(held(made.roles[0], turns, 0.5)["leftMiddle1"], STILL)

    def test_a_hand_that_holds_a_thing_keeps_its_shape_whatever_the_action_does(self) -> None:
        turned: Turn = (0, 0, -4, 0)
        turns: dict[str, Turn] = dict.fromkeys(BONES, STILL) | {"leftMiddle1": turned}
        grip = DUMMY.definition.hands["gripping"].middle
        for side, left, right in (
            ("left", (0, 0, -grip, 0), STILL),
            ("right", turned, (0, 0, grip, 0)),
        ):
            made = scenery(character(holds={side: "flag"}))
            for time in (0, 3):
                with self.subTest(side=side, time=time):
                    found = held(made.roles[0], turns, time)
                    self.assertEqual((found["leftMiddle1"], found["rightMiddle1"]), (left, right))
                    self.assertEqual(found["leftUpperArm"], STILL)


class EntranceTest(CloseTest):
    def entrance(
        self, enter: str | None, leave: str | None
    ) -> tuple[Keys[list[float]], Keys[list[float]]]:
        """Returns how a character that is 3 metres away in its last frame and not in its first
        comes and goes, and what it does close to the viewer and far away."""
        made = scenery(character(enter=enter, exit=leave))
        shown = (standing(0, 0), *[standing(0, -1)] * 58, standing(0, -3))
        near, far = (
            Video(10, round(1000 * SPACE.height(depth) * 16 / 9), round(1000 * SPACE.height(depth)))
            for depth in (0, 3)
        )
        first = motion(100, 160, enter, None, near)
        last = motion(100, 160, None, leave, far)
        expected = [key for key in first if key[0] <= 105] + [key for key in last if key[0] > 105]
        return entrance(made, Played(made.roles[0], (), shown, (), 1.2, 0.3)), expected

    def test_a_character_cuts_in_and_out_without_an_animation(self) -> None:
        found, expected = self.entrance(None, None)
        self.assertEqual(found, expected)
        self.assertEqual([frame for frame, _ in found], [0, 100, 160])

    def test_a_slide_is_as_wide_as_the_picture_is_where_the_character_stands(self) -> None:
        found, expected = self.entrance("slide-in-left", "slide-out-right")
        self.assertEqual(found, expected)
        across = [abs(value[1]) for _, value in found]
        self.assertGreater(max(across[-6:]), 1.5 * max(across[:6]))

    def test_the_first_half_enters_and_the_second_leaves(self) -> None:
        made = scenery(character(enter="fade-in", exit="fade-out"), windows={0: (100, 110)})
        shown = tuple([standing(0, 0)] * 10)
        found = entrance(made, Played(made.roles[0], (), shown, (), 1.2, 0.3))
        size = Video(10, round(1000 * SPACE.height(0) * 16 / 9), round(1000 * SPACE.height(0)))
        self.assertEqual(found, motion(100, 110, "fade-in", "fade-out", size))


class MemberTest(CloseTest):
    def test_a_member_holds_the_model_and_every_change(self) -> None:
        made = scenery(character({"after": 1, "go": {"x": 0.8, "depth": 1}}))
        found = acted(made)
        self.assertEqual(
            list(found),
            ["model", "groups", "holds", "motion", "place", "shift", "turns", "shapes"],
        )
        self.assertEqual(found["model"], "characters/dummy/v2/model/character.glb")
        self.assertEqual((found["groups"], found["holds"]), (GROUPS, {}))
        self.assertEqual([frame for frame, _ in found["motion"]], [0, 100, 160])
        played = play(made, 0)
        for index in (0, 25, 59):
            with self.subTest(index=index):
                shown = played.shown[index]
                place = [round(value, 4) for value in (*shown.place, shown.heading)]
                self.assert_close(at(found["place"], 100 + index), place)
                self.assert_close(
                    at(found["shift"], 100 + index),
                    [round(value, 4) for value in shown.posed.shift],
                )
                self.assertEqual(set(found["turns"]), set(BONES))
                self.assert_close(
                    at(found["turns"]["leftUpperLeg"], 100 + index),
                    [round(value, 2) for value in shown.posed.turns["leftUpperLeg"]],
                )
        self.assertEqual({found[name][0][0] for name in ("place", "shift")}, {100})
        self.assertEqual({keys[0][0] for keys in found["turns"].values()}, {100})
        self.assertLessEqual(set(found["shapes"]), set(SHAPES))

    def test_a_mouth_that_is_no_longer_spoken_closes(self) -> None:
        found = acted(
            scenery(
                character({"expression": "happy"}, {"after": 3, "expression": "neutral"}),
                lines=(Spoken(110, 120, ((0.0, "D"),)),),
                timing=Schedule(((130, 132),), 4.0, 0.0),
            )
        )["shapes"]
        self.assertEqual(found["mouth/d"], [[100, 0], [110, 1], [120, 0]])
        self.assertEqual(found["eyes/closed"], [[100, 0], [130, 1], [132, 0]])
        happy = found["mouth/happy"]
        self.assertEqual([at(happy, frame) for frame in (100, 115, 125, 135)], [1, 0.4, 1, 0])

    def test_a_character_looks_and_holds_its_hands_as_the_acts_say(self) -> None:
        made = scenery(
            character(
                {"look": {"x": 1, "y": 0}, "hands": {"left": "gripping"}},
                {"after": 2, "look": "ahead"},
            ),
            windows={0: (105, 160)},
        )
        found = acted(made)
        self.assertGreater(found["shapes"]["look/up"][0][1], 0.2)
        self.assertGreater(at(found["shapes"]["look/up"], 119), 0.2)
        self.assertEqual(at(found["shapes"]["look/up"], 159), 0)
        self.assertGreater(at(found["turns"]["head"], 105)[1], 5)
        self.assertLess(abs(at(found["turns"]["head"], 159)[1]), 5)
        grip = DUMMY.definition.hands["gripping"].middle
        self.assertEqual(at(found["turns"]["leftMiddle1"], 105), [0, 0, -grip, 0])

    def test_a_member_names_the_thing_in_each_hand_and_holds_it_from_the_first_frame(self) -> None:
        found = acted(scenery(character({"action": "wave"}, holds={"right": "flag"})))
        flag = "characters/dummy/v2/model/props/flag.glb"
        self.assertEqual(found["holds"], {"right": flag})
        grip = DUMMY.definition.hands["gripping"].middle
        self.assertEqual(found["turns"]["rightMiddle1"], [[100, [0, 0, grip, 0]]])

    def test_an_animal_opens_its_mouth_with_the_sound_that_it_makes(self) -> None:
        made = scenery(
            dog({"after": 1, "sound": "bark"}, {"after": 3, "action": "bark"}),
            windows={0: (105, 160)},
        )
        found = acted(made)
        self.assertEqual(found["model"], "characters/companions/dummy/v1/model/character.glb")
        self.assertEqual(set(found["turns"]), set(DOG.skeleton.bones))
        jaw = found["turns"]["jaw"]
        self.assertEqual([at(jaw, frame)[0] for frame in (105, 109)], [0, 0])
        self.assertGreaterEqual(at(jaw, 110)[0], 9.8)
        self.assertGreater(max(at(jaw, frame)[0] for frame in range(110, 115)), 27.9)

    def test_an_action_shows_on_the_face_until_an_expression_does(self) -> None:
        made = scenery(dog({"action": "sleep"}, {"after": 3, "expression": "surprised"}))
        found = acted(made)["shapes"]
        self.assertGreater(at(found["eyes/closed"], 125), 0.9)
        self.assertEqual(at(found["eyes/closed"], 140), 0)
        self.assertEqual(at(found["eyes/wide"], 140), 1)

    def test_characters_look_at_each_other_where_they_are(self) -> None:
        made = scenery(
            character(id="one", x=0.3),
            {"type": "text", "text": "Hi"},
            character({"look": "one"}, id="two", x=0.7),
        )
        self.assertLess(at(acted(made, 2)["turns"]["head"], 100)[1], -10)

    def test_an_expression_counts_from_when_the_character_is_on_screen(self) -> None:
        made = scenery(character({"after": 1, "expression": "sad"}), windows={0: (105, 160)})
        brows = acted(made)["shapes"]["brows/sad"]
        self.assertEqual([at(brows, frame) for frame in (110, 113)], [0, 1])


class LivelyTest(CloseTest):
    TIMED = SceneTime("walk", 100, 400, (LineTime("l01", 110, 120),))

    def lively(self, *acts: dict[str, Any], seed: int = 7, **fields: Any) -> dict[str, Any]:
        lively = fields.pop("lively", 1)
        made = scenery(character(*acts, lively=lively), timed=self.TIMED, **fields)
        return acted(replace(made, life=replace(made.life, key=f"{seed}/walk")))

    def test_a_character_is_alive_without_an_act_and_still_when_it_is_told_so(self) -> None:
        alive, still = self.lively(), self.lively(lively=0)
        self.assertNotEqual(alive["turns"]["spine"], still["turns"]["spine"])
        self.assertGreater(max(abs(at(alive["turns"]["head"], at_)[1]) for at_ in FRAMES), 5)
        self.assertEqual(self.lively(), alive)
        self.assertNotEqual(self.lively(seed=8)["turns"], alive["turns"])

    def test_what_the_author_names_wins_as_long_as_it_lasts(self) -> None:
        acts = (
            {"after": 5, "action": "wave", "look": "viewer", "expression": "happy"},
            {"after": 12, "look": "ahead", "expression": "neutral"},
        )
        sounds = [{"asset": "bang", "after": 6, "gain": 1}, {"asset": "bang", "after": 20}]
        alive = self.lively(*acts, sounds=sounds)
        still = self.lively(*acts, sounds=sounds, lively=0)
        for frame in range(156, 170):
            for bone in ("rightUpperArm", "rightLowerArm", "spine", "head", "leftUpperLeg"):
                self.assert_close(
                    at(alive["turns"][bone], frame), at(still["turns"][bone], frame), frame
                )
        for shape, expected in (("eyes/wide", 0), ("mouth/happy", 1)):
            self.assertEqual(
                {at(alive["shapes"][shape], frame) for frame in (165, 170)}, {expected}
            )
        self.assertEqual(max(at(alive["shapes"]["eyes/wide"], frame) for frame in FRAMES), 0.5)

    def test_a_situation_shows_in_the_posture_and_the_face(self) -> None:
        tired = self.lively(situations=[{"after": 5, "holds": ["tired"]}], lively=0)
        calm = self.lively(lively=0)
        self.assertEqual(at(tired["turns"]["spine"], 140), at(calm["turns"]["spine"], 140))
        bent = at(tired["turns"]["spine"], 200)[0] - at(calm["turns"]["spine"], 200)[0]
        self.assertAlmostEqual(bent, 9, places=1)
        self.assertEqual([at(tired["shapes"]["eyes/half"], at_) for at_ in (140, 200)], [0, 0.55])


class FilmedStageTest(CloseTest):
    CAMERA = ({"after": 1, "frame": "close", "seconds": 1},)
    VIDEO = Video(10, 64, 36)

    def staged(self, scene: Filmed) -> Any:
        return json.loads(json.dumps(filmed_stage(scene, self.VIDEO, {"ref": "meadow@v1"})))

    def test_the_camera_and_the_environment_travel_with_the_characters(self) -> None:
        scene = filmed(character(place="gate"), camera=self.CAMERA)
        found = self.staged(scene)
        self.assertEqual(list(found), ["view", "size", "reach", "cast", "camera", "world"])
        self.assertEqual(found["view"], json.loads(json.dumps(VIEW)))
        self.assertEqual((found["size"], found["world"]), ([64, 36], {"ref": "meadow@v1"}))
        self.assertEqual(found["reach"], [-2, -1, 1.3])
        ways = path(scene)
        self.assertEqual(found["camera"][0], [100, [0, 0, 0]])
        for index in (0, 10, 15, 19, 20, 59):
            with self.subTest(index=index):
                expected = [round(value, 4) for value in ways[index].tolist()]
                self.assert_close(at(found["camera"], 100 + index), expected)
        self.assertEqual(max(frame for frame, _ in found["camera"]), 120)

    def test_a_character_that_looks_at_the_viewer_follows_the_camera(self) -> None:
        aside = {"after": 1, "show": ["mill"], "seconds": 1}
        found = self.staged(filmed(character({"look": "viewer"}, across=-1.5), camera=(aside,)))
        turns = found["cast"][0]["turns"]["head"]
        self.assertGreater(at(turns, 159)[1], at(turns, 100)[1] + 5)

    def test_a_scene_without_characters_shows_its_environment(self) -> None:
        found = self.staged(filmed(camera=({"show": ["oak"]},)))
        self.assertEqual((found["cast"], found["reach"]), ([], [0, 0, 1.3]))

    def test_a_camera_that_shows_too_much_is_reported(self) -> None:
        scene = filmed(character(across=7.5), camera=({},))
        with self.assertRaises(ComposeError) as caught:
            self.staged(scene)
        self.assertEqual(str(caught.exception), check(scene, path(scene)))


class StageTest(CloseTest):
    def test_the_shadows_reach_around_all_places_of_all_characters(self) -> None:
        role = scenery(character()).roles[0]
        cast = [
            Played(role, (), (standing(-1, 0), standing(2, 0)), (), 1.2, 0.3),
            Played(role, (), (standing(0, -4),), (), 1.2, 0.3),
        ]
        self.assertEqual(reach(cast), [0.5, -2, 3.8])
        self.assertEqual(reach(cast[1:]), [0, -4, 1.3])

    def test_a_stage_shows_every_character_of_the_scene_in_order(self) -> None:
        made = scenery(character(x=0.3), {"type": "text", "text": "Hi"}, character(id="b", x=0.7))
        found = json.loads(json.dumps(stage(made, 64, 48)))
        self.assertEqual(list(found), ["view", "size", "reach", "cast"])
        self.assertEqual(found["view"], json.loads(json.dumps(VIEW)))
        self.assertEqual(found["size"], [64, 48])
        self.assertEqual(found["cast"], [acted(made, 0), acted(made, 2)])
        self.assertEqual(found["reach"][:2], [0, 0])
        self.assertAlmostEqual(found["reach"][2], 1.3 + SPACE.ground(0.7, 0)[0], places=3)
