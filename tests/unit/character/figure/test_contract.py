import unittest

from animonio.character.figure.contract import (
    BONES,
    FEELINGS,
    FOUR_LEGGED,
    HAND_SHAPES,
    LIMBS,
    RELAXED,
    SHAPES,
    SIDES,
    SKELETONS,
    STANCE,
    TRUNK,
    TWO_LEGGED,
    Bone,
    Limb,
    front,
    hind,
    limb,
    mirrored,
    paired,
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

    def test_an_animal_has_28_bones(self) -> None:
        skeleton = SKELETONS[FOUR_LEGGED]
        self.assertEqual(
            list(skeleton.trunk),
            ["hips", "spine", "chest", "neck", "head", "jaw", "tail1", "tail2", "tail3", "tail4"],
        )
        self.assertEqual(
            list(skeleton.limbs),
            [
                "Ear",
                "FrontShoulder",
                "FrontUpper",
                "FrontLower",
                "FrontPaw",
                "HindUpper",
                "HindLower",
                "HindHock",
                "HindPaw",
            ],
        )
        self.assertEqual(
            list(skeleton.bones),
            [
                *skeleton.trunk,
                *(f"{side}{name}" for side in SIDES for name in skeleton.limbs),
            ],
        )
        self.assertEqual(len(skeleton.bones), 28)
        self.assertEqual(skeleton.bones["rightHindHock"].parent, "rightHindLower")

    def test_every_bone_but_the_hips_hangs_on_a_bone_listed_before_it(self) -> None:
        for kind, skeleton in SKELETONS.items():
            bones = skeleton.bones
            names = list(bones)
            self.assertEqual([name for name in names if bones[name].parent is None], ["hips"])
            for position, name in enumerate(names[1:], start=1):
                with self.subTest(kind=kind, bone=name):
                    self.assertIn(bones[name].parent, names[:position])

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
                self.assertEqual(limb(side, Bone("chest"), LIMBS), Bone("chest"))

    def test_the_left_side_keeps_the_limits_and_the_right_side_mirrors_all_but_x(self) -> None:
        bone = Bone("Shoulder", x=(-160, 50), y=(-60, 40), z=(-45, 110), twist=(-70, 30))
        self.assertEqual(
            limb("left", bone, LIMBS),
            Bone("leftShoulder", x=(-160, 50), y=(-60, 40), z=(-45, 110), twist=(-70, 30)),
        )
        self.assertEqual(
            limb("right", bone, LIMBS),
            Bone("rightShoulder", x=(-160, 50), y=(-40, 60), z=(-110, 45), twist=(-30, 70)),
        )

    def test_both_sides_have_every_limb_and_hang_on_the_trunk(self) -> None:
        trunk = {"hips": Bone(None)}
        limbs = {"Upper": Bone("hips", y=(-1, 2)), "Lower": Bone("Upper", x=(-3, 4))}
        self.assertEqual(
            paired(trunk, limbs),
            {
                "hips": Bone(None),
                "leftUpper": Bone("hips", y=(-1, 2)),
                "leftLower": Bone("leftUpper", x=(-3, 4)),
                "rightUpper": Bone("hips", y=(-2, 1)),
                "rightLower": Bone("rightUpper", x=(-3, 4)),
            },
        )

    def test_every_limit_holds_the_rest_pose_and_mirrors_back_to_itself(self) -> None:
        for kind, name, bone in (
            (kind, name, bone)
            for kind, skeleton in SKELETONS.items()
            for name, bone in skeleton.bones.items()
        ):
            for axis, span in (("x", bone.x), ("y", bone.y), ("z", bone.z), ("twist", bone.twist)):
                with self.subTest(kind=kind, bone=name, axis=axis):
                    self.assertLessEqual(span[0], 0)
                    self.assertGreaterEqual(span[1], 0)
                    self.assertEqual(mirrored(mirrored(span)), span)


class SkeletonsTest(unittest.TestCase):
    def test_a_skeleton_is_listed_under_its_kind(self) -> None:
        self.assertEqual(list(SKELETONS), ["two-legged", "four-legged"])
        for kind, skeleton in SKELETONS.items():
            self.assertEqual(skeleton.kind, kind)

    def test_the_legs_are_chains_of_bones_that_end_in_a_foot(self) -> None:
        self.assertEqual(SKELETONS[TWO_LEGGED].feet, ("leftFoot", "rightFoot"))
        self.assertEqual(
            SKELETONS[FOUR_LEGGED].feet,
            ("leftFrontPaw", "rightFrontPaw", "leftHindPaw", "rightHindPaw"),
        )
        for kind, skeleton in SKELETONS.items():
            for name, leg in skeleton.legs.items():
                with self.subTest(kind=kind, leg=name):
                    chain = [bone for bone in (leg.upper, leg.lower, leg.hock, leg.foot) if bone]
                    self.assertEqual(
                        [skeleton.bones[bone].parent for bone in chain[1:]], chain[:-1]
                    )
                    self.assertEqual(leg.elbow, "Front" in name)
                    self.assertEqual(leg.hock is not None, "Hind" in name)

    def test_an_animal_has_elbows_in_front_and_hocks_behind(self) -> None:
        self.assertEqual(
            front("left"),
            Limb("leftFrontUpper", "leftFrontLower", None, "leftFrontPaw", elbow=True),
        )
        self.assertEqual(
            hind("right"),
            Limb("rightHindUpper", "rightHindLower", "rightHindHock", "rightHindPaw"),
        )

    def test_the_legs_that_turn_a_character_take_turns(self) -> None:
        for kind, skeleton in SKELETONS.items():
            with self.subTest(kind=kind):
                self.assertCountEqual(
                    [leg for beat in skeleton.beats for leg in beat], skeleton.legs
                )
        self.assertEqual(
            SKELETONS[FOUR_LEGGED].beats, (("leftFront", "rightHind"), ("rightFront", "leftHind"))
        )

    def test_the_bones_that_a_skeleton_names_are_its_own(self) -> None:
        for kind, skeleton in SKELETONS.items():
            with self.subTest(kind=kind):
                named = {*skeleton.seat, *skeleton.stance, *skeleton.free}
                self.assertEqual(named - skeleton.bones.keys(), set())

    def test_an_animal_pants_barks_and_whines_and_has_no_hands(self) -> None:
        human, animal = SKELETONS[TWO_LEGGED], SKELETONS[FOUR_LEGGED]
        self.assertEqual(animal.shapes, (*SHAPES, "mouth/pant"))
        self.assertEqual(animal.empties, ("mouthGrip", "collarRing"))
        self.assertEqual(animal.calls, ("bark", "whine"))
        self.assertEqual(animal.hand_shapes, ())
        self.assertEqual((human.shapes, human.calls), (SHAPES, ()))
        self.assertEqual(human.empties, ("leftGrip", "rightGrip"))
        self.assertEqual(human.hand_shapes, HAND_SHAPES)

    def test_only_the_tail_and_the_ears_move_on_top_of_every_action(self) -> None:
        self.assertEqual(SKELETONS[TWO_LEGGED].free, frozenset())
        self.assertEqual(
            SKELETONS[FOUR_LEGGED].free,
            {"tail1", "tail2", "tail3", "tail4", "leftEar", "rightEar"},
        )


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
