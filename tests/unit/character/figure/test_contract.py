import unittest

from animonio.character.figure.contract import (
    BONES,
    FEELINGS,
    HAND_SHAPES,
    LIMBS,
    RELAXED,
    SHAPES,
    SIDES,
    STANCE,
    TRUNK,
    Bone,
    limb,
    mirrored,
)


class BonesTest(unittest.TestCase):
    def test_the_trunk_and_both_sides_have_33_bones(self) -> None:
        self.assertEqual(list(TRUNK), ["hips", "spine", "chest", "neck", "head"])
        self.assertEqual(
            list(LIMBS),
            [
                "Shoulder",
                "UpperArm",
                "LowerArm",
                "Hand",
                "Thumb",
                "Index1",
                "Index2",
                "Middle1",
                "Middle2",
                "Little1",
                "Little2",
                "UpperLeg",
                "LowerLeg",
                "Foot",
            ],
        )
        self.assertEqual(
            list(BONES), [*TRUNK, *(f"{side}{name}" for side in SIDES for name in LIMBS)]
        )
        self.assertEqual(len(BONES), 33)

    def test_every_bone_but_the_hips_hangs_on_a_bone_listed_before_it(self) -> None:
        names = list(BONES)
        self.assertEqual([name for name in names if BONES[name].parent is None], ["hips"])
        for position, name in enumerate(names[1:], start=1):
            with self.subTest(bone=name):
                self.assertIn(BONES[name].parent, names[:position])

    def test_a_limb_hangs_on_its_own_side_or_on_the_trunk(self) -> None:
        for bone, parent in (
            ("leftShoulder", "chest"),
            ("rightShoulder", "chest"),
            ("leftUpperLeg", "hips"),
            ("rightHand", "rightLowerArm"),
            ("leftIndex2", "leftIndex1"),
        ):
            with self.subTest(bone=bone):
                self.assertEqual(BONES[bone].parent, parent)

    def test_a_bone_of_the_trunk_keeps_its_name_as_the_parent_of_a_limb(self) -> None:
        for side in SIDES:
            with self.subTest(side=side):
                self.assertEqual(limb(side, Bone("chest")), Bone("chest"))

    def test_the_left_side_keeps_the_limits_and_the_right_side_mirrors_all_but_x(self) -> None:
        bone = Bone("Shoulder", x=(-160, 50), y=(-60, 40), z=(-45, 110), twist=(-70, 30))
        self.assertEqual(
            limb("left", bone),
            Bone("leftShoulder", x=(-160, 50), y=(-60, 40), z=(-45, 110), twist=(-70, 30)),
        )
        self.assertEqual(
            limb("right", bone),
            Bone("rightShoulder", x=(-160, 50), y=(-40, 60), z=(-110, 45), twist=(-30, 70)),
        )

    def test_every_limit_holds_the_rest_pose_and_mirrors_back_to_itself(self) -> None:
        for name, bone in BONES.items():
            for axis, span in (("x", bone.x), ("y", bone.y), ("z", bone.z), ("twist", bone.twist)):
                with self.subTest(bone=name, axis=axis):
                    self.assertLessEqual(span[0], 0)
                    self.assertGreaterEqual(span[1], 0)
                    self.assertEqual(mirrored(mirrored(span)), span)


class NamesTest(unittest.TestCase):
    def test_the_shape_keys_are_the_mouths_brows_lids_and_looks(self) -> None:
        self.assertEqual(
            SHAPES,
            (
                "mouth/a",
                "mouth/b",
                "mouth/c",
                "mouth/d",
                "mouth/e",
                "mouth/f",
                "mouth/g",
                "mouth/h",
                "mouth/happy",
                "mouth/sad",
                "mouth/surprised",
                "mouth/afraid",
                "mouth/determined",
                "brows/happy",
                "brows/sad",
                "brows/surprised",
                "brows/afraid",
                "brows/determined",
                "eyes/closed",
                "eyes/half",
                "eyes/wide",
                "look/left",
                "look/right",
                "look/up",
                "look/down",
            ),
        )

    def test_every_character_has_five_feelings_and_four_hand_shapes(self) -> None:
        self.assertEqual(FEELINGS, ("happy", "sad", "surprised", "afraid", "determined"))
        self.assertEqual(HAND_SHAPES, (RELAXED, "open", "pointing", "gripping"))

    def test_the_stance_lowers_both_arms_alike_within_their_limits(self) -> None:
        self.assertEqual(STANCE, {"leftUpperArm": (0, 0, -25, 0), "rightUpperArm": (0, 0, 25, 0)})
        for name, (_, _, z, _) in STANCE.items():
            with self.subTest(bone=name):
                low, high = BONES[name].z
                self.assertTrue(low <= z <= high)
