import unittest
from typing import Any

from pydantic import ValidationError

from animonio.character.figure.action.definition import Action, Angles, Contact, Pose, Shift
from animonio.character.figure.contract import SKELETONS

ACTION: dict[str, Any] = {"loop": True, "seconds": 1.5, "contacts": [], "poses": [{"at": 0}]}
CONTACT = {"bone": "hips", "starts": 0, "flat": 1, "rises": 2, "ends": 3}


def errors(**fields: object) -> list[tuple[object, ...]]:
    try:
        Action.model_validate(ACTION | fields)
    except ValidationError as error:
        return [(*details["loc"], details["type"]) for details in error.errors()]
    return []


class ActionTest(unittest.TestCase):
    def test_an_action_goes_nowhere_and_is_neither_mirrored_nor_kept_until_it_says_so(self) -> None:
        action = Action.model_validate(ACTION)
        self.assertEqual((action.mirrored, action.stays, action.speed), (False, False, 0))
        self.assertEqual(action.poses, [Pose(at=0, hips=None, hands={}, turns={}, face={})])
        self.assertEqual((action.skeleton, action.over), ("two-legged", False))

    def test_a_mirrored_action_lasts_twice_as_long(self) -> None:
        self.assertEqual(Action.model_validate(ACTION).length, 1.5)
        self.assertEqual(Action.model_validate(ACTION | {"mirrored": True}).length, 3)

    def test_what_a_pose_or_a_contact_leaves_out_has_a_default(self) -> None:
        self.assertEqual(Angles(), Angles(x=None, y=None, z=None, twist=None))
        self.assertEqual(Shift(), Shift(left=None, up=None, ahead=None))
        contact = Contact.model_validate(CONTACT)
        self.assertEqual((contact.left, contact.ahead), (0, 0))

    def test_the_other_fields_are_required(self) -> None:
        with self.assertRaises(ValidationError) as caught:
            Action.model_validate({"poses": [{}], "contacts": [{}]})
        self.assertEqual(
            [(*details["loc"], details["type"]) for details in caught.exception.errors()],
            [
                ("loop", "missing"),
                ("seconds", "missing"),
                *(("contacts", 0, field, "missing") for field in CONTACT),
                ("poses", 0, "at", "missing"),
            ],
        )

    def test_an_action_lasts_and_moves_forwards(self) -> None:
        self.assertEqual(errors(seconds=0), [("seconds", "greater_than")])
        self.assertEqual(errors(speed=0), [])
        self.assertEqual(errors(speed=-0.1), [("speed", "greater_than_equal")])
        self.assertEqual(errors(poses=[]), [("poses", "too_short")])

    def test_an_action_moves_a_skeleton_of_the_contract(self) -> None:
        self.assertEqual([errors(skeleton=kind) for kind in SKELETONS], [[], []])
        self.assertEqual(errors(skeleton="six-legged"), [("skeleton", "literal_error")])

    def test_a_face_shows_a_shape_key_no_more_than_fully(self) -> None:
        self.assertEqual(errors(poses=[{"at": 0, "face": {"eyes/closed": 1}}]), [])
        self.assertEqual(
            errors(poses=[{"at": 0, "face": {"eyes/closed": 1.1}}]),
            [("poses", 0, "face", "eyes/closed", "less_than_equal")],
        )

    def test_only_the_feet_and_the_hips_touch_the_ground(self) -> None:
        for bone in (*(foot for one in SKELETONS.values() for foot in one.feet), "hips"):
            with self.subTest(bone):
                self.assertEqual(errors(contacts=[CONTACT | {"bone": bone}]), [])
        self.assertEqual(
            errors(contacts=[CONTACT | {"bone": "head"}]),
            [("contacts", 0, "bone", "literal_error")],
        )

    def test_a_pose_names_the_hands_by_their_side(self) -> None:
        self.assertEqual(errors(poses=[{"at": 0, "hands": {"left": "open", "right": "open"}}]), [])
        self.assertEqual(
            errors(poses=[{"at": 0, "hands": {"both": "open"}}]),
            [("poses", 0, "hands", "both", "[key]", "literal_error")],
        )
