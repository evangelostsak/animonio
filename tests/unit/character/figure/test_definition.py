import unittest

from pydantic import ValidationError

from animonio.character.figure.contract import FOUR_LEGGED, SKELETONS, TWO_LEGGED
from animonio.character.figure.definition import (
    KIND,
    Definition,
    Expression,
    Hand,
    Outfit,
    Wardrobe,
    bent,
    standing,
)
from tests.unit.character.figure.glbs import definition, wardrobe

HAND = {"thumb": 0, "index": 0, "middle": 0, "little": 0}
BENT = Hand(thumb=5, index=10, middle=20, little=30)
LEFT = {
    "leftThumb": (0, -5, 0, 0),
    "leftIndex1": (0, 0, -10, 0),
    "leftIndex2": (0, 0, -10, 0),
    "leftMiddle1": (0, 0, -20, 0),
    "leftMiddle2": (0, 0, -20, 0),
    "leftLittle1": (0, 0, -30, 0),
    "leftLittle2": (0, 0, -30, 0),
}
RIGHT = {
    "rightThumb": (0, 5, 0, 0),
    "rightIndex1": (0, 0, 10, 0),
    "rightIndex2": (0, 0, 10, 0),
    "rightMiddle1": (0, 0, 20, 0),
    "rightMiddle2": (0, 0, 20, 0),
    "rightLittle1": (0, 0, 30, 0),
    "rightLittle2": (0, 0, 30, 0),
}


def errors(model: type[Definition | Wardrobe], document: object) -> list[tuple[object, ...]]:
    try:
        model.model_validate(document)
    except ValidationError as error:
        return [(*details["loc"], details["type"]) for details in error.errors()]
    return []


class DefinitionTest(unittest.TestCase):
    def test_a_complete_definition_is_valid(self) -> None:
        character = Definition.model_validate(definition())
        self.assertEqual((character.name, character.kind, KIND), ("Doll", "3d", "3d"))
        self.assertEqual(character.hands["open"], Hand(thumb=5, index=10, middle=15, little=20))

    def test_the_fields_of_every_character_are_required_and_a_canvas_is_unknown(self) -> None:
        self.assertEqual(
            errors(Definition, {"canvas": {"width": 64, "height": 96}}),
            [
                *((field, "missing") for field in ("name", "kind", "input", "expressions")),
                ("canvas", "extra_forbidden"),
            ],
        )

    def test_the_kind_is_always_3d(self) -> None:
        self.assertEqual(errors(Definition, definition(kind="puppet")), [("kind", "literal_error")])

    def test_an_expression_is_neutral_with_open_eyes_until_it_says_otherwise(self) -> None:
        character = Definition.model_validate(definition(expressions={"calm": {}}))
        self.assertEqual(
            character.expressions["calm"], Expression(brows=None, eyes="open", mouth=None)
        )

    def test_the_eyes_of_an_expression_are_open_half_closed_or_wide(self) -> None:
        for eyes in ("open", "half", "closed", "wide"):
            with self.subTest(eyes=eyes):
                expressions = {"calm": {"eyes": eyes}}
                self.assertEqual(errors(Definition, definition(expressions=expressions)), [])
        self.assertEqual(
            errors(Definition, definition(expressions={"calm": {"eyes": "shut"}})),
            [("expressions", "calm", "eyes", "literal_error")],
        )

    def test_an_expression_names_its_shapes_and_none_for_open_eyes(self) -> None:
        for fields, shapes in (
            ({}, ()),
            ({"brows": "sad"}, ("brows/sad",)),
            ({"eyes": "half", "mouth": "happy"}, ("eyes/half", "mouth/happy")),
            (
                {"brows": "sad", "eyes": "wide", "mouth": "afraid"},
                ("brows/sad", "eyes/wide", "mouth/afraid"),
            ),
        ):
            with self.subTest(fields=fields):
                self.assertEqual(Expression.model_validate(fields).shapes, shapes)

    def test_brows_mouths_and_all_names_are_ids(self) -> None:
        expressions = {"Calm": {}, "mild": {"brows": "Up", "mouth": "mouth/a"}}
        self.assertEqual(
            errors(Definition, definition(expressions=expressions, hands={"a b": HAND})),
            [
                ("expressions", "Calm", "[key]", "string_pattern_mismatch"),
                ("expressions", "mild", "brows", "string_pattern_mismatch"),
                ("expressions", "mild", "mouth", "string_pattern_mismatch"),
                ("hands", "a b", "[key]", "string_pattern_mismatch"),
            ],
        )

    def test_a_finger_joint_bends_up_to_90_and_the_thumb_up_to_35_degrees(self) -> None:
        widest = {"thumb": 35, "index": 90, "middle": 90, "little": 90}
        self.assertEqual(errors(Definition, definition(hands={"flat": HAND, "fist": widest})), [])
        self.assertEqual(
            errors(
                Definition,
                definition(hands={"wild": {name: angle + 1 for name, angle in widest.items()}}),
            ),
            [("hands", "wild", finger, "less_than_equal") for finger in widest],
        )
        self.assertEqual(
            errors(Definition, definition(hands={"bent": dict.fromkeys(HAND, -1)})),
            [("hands", "bent", finger, "greater_than_equal") for finger in HAND],
        )

    def test_a_hand_names_every_finger(self) -> None:
        self.assertEqual(
            errors(Definition, definition(hands={"flat": {}})),
            [("hands", "flat", finger, "missing") for finger in HAND],
        )

    def test_fingers_bend_towards_the_palm_of_their_own_side(self) -> None:
        self.assertEqual(bent(BENT, "left"), LEFT)
        self.assertEqual(bent(BENT, "right"), RIGHT)

    def test_a_standing_character_holds_both_hands_alike_beside_its_body(self) -> None:
        arms = {"leftUpperArm": (0, 0, -25, 0), "rightUpperArm": (0, 0, 25, 0)}
        self.assertEqual(
            standing(SKELETONS[TWO_LEGGED], {"open": Hand(**HAND), "relaxed": BENT}),
            arms | LEFT | RIGHT,
        )

    def test_a_character_without_hands_stands_in_its_rest_pose(self) -> None:
        self.assertEqual(standing(SKELETONS[FOUR_LEGGED], {}), {})

    def test_a_character_is_two_legged_and_makes_no_sounds_until_it_says_otherwise(self) -> None:
        character = Definition.model_validate(definition())
        self.assertEqual((character.skeleton, character.sounds), ("two-legged", {}))
        self.assertEqual(errors(Definition, definition(skeleton="four-legged")), [])
        self.assertEqual(
            errors(Definition, definition(skeleton="six-legged")), [("skeleton", "literal_error")]
        )

    def test_a_thing_to_hold_names_the_hand_shape_that_holds_it(self) -> None:
        self.assertEqual(Definition.model_validate(definition()).props, {})
        self.assertEqual(
            errors(Definition, definition(props={"flag": {}, "Big Cup": {"hand": "open"}})),
            [
                ("props", "flag", "hand", "missing"),
                ("props", "Big Cup", "[key]", "string_pattern_mismatch"),
            ],
        )

    def test_a_character_that_never_speaks_has_no_voice(self) -> None:
        self.assertIsNone(Definition.model_validate(definition(voice=None)).voice)

    def test_a_sound_names_its_file_its_source_and_its_license(self) -> None:
        self.assertEqual(
            errors(Definition, definition(sounds={"bark": {}})),
            [("sounds", "bark", field, "missing") for field in ("file", "source", "license")],
        )
        sound = {"file": "../bark.wav", "source": "Made", "license": "MIT"}
        self.assertEqual(
            errors(Definition, definition(sounds={"bark": sound})),
            [("sounds", "bark", "file", "string_pattern_mismatch")],
        )


class WardrobeTest(unittest.TestCase):
    def test_a_wardrobe_has_groups_outfits_and_accessories(self) -> None:
        self.assertEqual(
            Wardrobe.model_validate(wardrobe()).outfits["plain"],
            Outfit(shows=["tunic"], accessories=[]),
        )
        self.assertEqual(
            errors(Wardrobe, {}),
            [(field, "missing") for field in ("always", "outfits", "accessories")],
        )

    def test_a_wardrobe_has_at_least_one_outfit(self) -> None:
        self.assertEqual(errors(Wardrobe, wardrobe(outfits={})), [("outfits", "too_short")])

    def test_outfits_and_accessories_name_every_list(self) -> None:
        self.assertEqual(
            errors(Wardrobe, wardrobe(outfits={"plain": {}}, accessories={"hat": {}})),
            [
                ("outfits", "plain", "shows", "missing"),
                ("outfits", "plain", "accessories", "missing"),
                ("accessories", "hat", "shows", "missing"),
                ("accessories", "hat", "hides", "missing"),
            ],
        )

    def test_an_outfit_shows_the_groups_of_always_and_its_own(self) -> None:
        self.assertEqual(
            Wardrobe.model_validate(wardrobe()).worn("plain", None), frozenset({"body", "tunic"})
        )

    def test_the_accessories_of_an_outfit_add_their_groups_and_hide_others(self) -> None:
        self.assertEqual(
            Wardrobe.model_validate(wardrobe()).worn("winter", None),
            frozenset({"body", "coat", "hat"}),
        )

    def test_named_accessories_replace_those_of_the_outfit(self) -> None:
        worn = Wardrobe.model_validate(wardrobe()).worn
        self.assertEqual(worn("winter", []), frozenset({"body", "tunic", "coat"}))
        self.assertEqual(worn("plain", ["hat"]), frozenset({"body", "hat"}))

    def test_what_a_character_always_wears_shows_unless_the_outfit_covers_it(self) -> None:
        outfits = {
            "plain": {"shows": [], "accessories": []},
            "winter": {"shows": ["coat"], "covers": ["watch"], "accessories": []},
        }
        worn = Wardrobe.model_validate(wardrobe(wears=["watch", "ring"], outfits=outfits)).worn
        self.assertEqual(worn("plain", None), frozenset({"body", "watch", "ring"}))
        self.assertEqual(worn("winter", None), frozenset({"body", "coat", "ring"}))
        accessories = {"glove": {"shows": ["glove"], "hides": ["ring"]}}
        gloved = Wardrobe.model_validate(
            wardrobe(wears=["ring"], outfits=outfits, accessories=accessories)
        )
        self.assertEqual(gloved.worn("plain", ["glove"]), frozenset({"body", "glove"}))

    def test_what_one_accessory_hides_stays_hidden_when_another_shows_it(self) -> None:
        accessories = {
            "hood": {"shows": ["hood"], "hides": ["hair"]},
            "bow": {"shows": ["hair", "bow"], "hides": []},
        }
        outfits = {"party": {"shows": [], "accessories": ["hood", "bow"]}}
        self.assertEqual(
            Wardrobe.model_validate(wardrobe(accessories=accessories, outfits=outfits)).worn(
                "party", None
            ),
            frozenset({"body", "hood", "bow"}),
        )
