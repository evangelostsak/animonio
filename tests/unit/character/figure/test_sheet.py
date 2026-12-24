import base64
import json
import math
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from animonio.character.figure import sheet
from animonio.character.figure.contract import (
    BONES,
    FIXED,
    FOUR_LEGGED,
    LIMBS,
    SIDES,
    SKELETONS,
    Turn,
)
from animonio.character.figure.definition import Definition, Wardrobe
from animonio.character.figure.files import Figure, load_figure, read_model
from animonio.character.figure.glb import Box, Model, Point
from animonio.character.figure.sheet import Body, Camera, Cell, Grid, Page
from animonio.stages.compose import glyphs
from animonio.stages.compose.build import COPIED, STATIC
from animonio.stages.compose.figure import THREE, import_map
from animonio.stages.compose.tracks import Video
from tests.unit.character.figure.glbs import definition, glb, wardrobe, write_figure
from tests.unit.environment.worlds import model as thing

SVG = "{http://www.w3.org/2000/svg}"
MIRRORED = "in degrees of the left side, which the right side mirrors"
RELAXED: dict[str, Turn] = {
    "leftThumb": (0, -5, 0, 0),
    "leftIndex1": (0, 0, -10, 0),
    "leftIndex2": (0, 0, -10, 0),
    "leftMiddle1": (0, 0, -15, 0),
    "leftMiddle2": (0, 0, -15, 0),
    "leftLittle1": (0, 0, -20, 0),
    "leftLittle2": (0, 0, -20, 0),
    "rightThumb": (0, 5, 0, 0),
    "rightIndex1": (0, 0, 10, 0),
    "rightIndex2": (0, 0, 10, 0),
    "rightMiddle1": (0, 0, 15, 0),
    "rightMiddle2": (0, 0, 15, 0),
    "rightLittle1": (0, 0, 20, 0),
    "rightLittle2": (0, 0, 20, 0),
}
PLAIN = frozenset({"body", "tunic"})
WINTER = frozenset({"body", "coat", "hat"})
STANDING: dict[str, Turn] = {
    "leftUpperArm": (0, 0, -25, 0),
    "rightUpperArm": (0, 0, 25, 0),
} | RELAXED
PLACES: dict[str, Point] = {
    "head": (0, 3, 0.5),
    "leftHand": (4, 2, 0),
    "leftMiddle2": (4, 0, 0),
    "rightHand": (-4, 2, 0),
    "rightMiddle2": (-4, 0, 0),
    "leftFoot": (1, 0.5, 0),
    "rightFoot": (-1, 0.5, 1),
}
BOXES = {
    "body": Box((-1, 0, -1), (1, 4, 1)),
    "tunic": Box((-1, 1, -1), (1, 5, 1)),
    "hat": Box((-1, 4, -1), (1, 9, 1)),
}
LONG = {
    "body": Box((-1, 0, -2), (1, 4, 5)),
    "tunic": Box((-1, 1, -3), (1, 5, 1)),
    "hat": Box((-1, 4, -9), (1, 9, 9)),
}


def body(
    places: dict[str, Point] | None = None,
    boxes: dict[str, Box] | None = None,
    outfits: dict[str, Any] | None = None,
    **fields: object,
) -> Body:
    bones: dict[str, Point] = dict.fromkeys(BONES, (0, 0, 0))
    worn = Wardrobe.model_validate(outfits or wardrobe())
    return Body(
        Figure(
            "doll", Path("characters/doll"), Definition.model_validate(definition(**fields)), worn
        ),
        Model(
            blender="5.3.1",
            bones=bones | (PLACES if places is None else places),
            shapes=frozenset(),
            empties=frozenset(),
            triangles={},
            boxes=BOXES if boxes is None else boxes,
            problems=(),
        ),
        worn.worn(next(iter(worn.outfits)), None),
    )


def dog(places: dict[str, Point] | None = None, boxes: dict[str, Box] | None = None) -> Body:
    bones: dict[str, Point] = dict.fromkeys(SKELETONS[FOUR_LEGGED].bones, (0, 0, 0))
    found = body(boxes=LONG if boxes is None else boxes, skeleton="four-legged", hands={})
    head: dict[str, Point] = {"head": (0, 3, 0.5)}
    return replace(found, model=replace(found.model, bones=bones | (places or head)))


def wearing(**outfits: list[str]) -> dict[str, Any]:
    return wardrobe(
        outfits={name: {"shows": shows, "accessories": []} for name, shows in outfits.items()}
    )


class CameraTest(unittest.TestCase):
    def test_a_camera_stands_as_far_away_as_its_picture_is_high(self) -> None:
        height = 20 * math.tan(math.radians(13))
        for azimuth, elevation, position in (
            (0, 0, [1, 2, 13]),
            (90, 0, [11, 2, 3]),
            (180, 0, [1, 2, -7]),
            (0, 90, [1, 12, 3]),
            (45, 30, [7.1237, 7, 9.1237]),
        ):
            with self.subTest(azimuth=azimuth, elevation=elevation):
                self.assertEqual(
                    sheet.view(Camera((1, 2, 3), height, azimuth, elevation)),
                    {"position": position, "target": [1, 2, 3], "fov": 26},
                )

    def test_the_target_is_written_to_the_tenth_of_a_millimetre(self) -> None:
        self.assertEqual(
            sheet.view(Camera((0.12345678, 0, 0), 1, 0))["target"],
            [0.1235, 0, 0],
        )

    def test_the_character_is_as_high_as_what_it_wears_first(self) -> None:
        self.assertEqual(body().top, 5)
        self.assertEqual(body(outfits=wearing(bare=[], dressed=["tunic"])).top, 4)
        self.assertEqual(body(boxes={}).top, 3)

    def test_the_face_fills_its_picture_from_the_neck_to_the_top(self) -> None:
        self.assertEqual(sheet.face(body()), (Camera((0, 3.96, 0.5), 2.5, 0, 0),))

    def test_each_hand_is_seen_from_its_own_side(self) -> None:
        self.assertEqual(
            sheet.hands(body(), 30),
            (Camera((-4, 1, 0), 6, -30), Camera((4, 1, 0), 6, 30)),
        )

    def test_a_thing_is_seen_from_outside_the_nearest_bone(self) -> None:
        arm: dict[str, Point] = {
            "leftUpperArm": (1, 3, 0),
            "leftLowerArm": (1, 1, 0),
            "leftHand": (1, 0, 0),
        }
        for name, middle, azimuth, elevation in (
            ("beside the upper arm", (1.5, 1.5, 0), 90, 0),
            ("in front of the upper arm", (1, 1.25, 0.25), 0, 0),
            ("past the end of the hand", (1.5, -0.5, 0.5), 45, -35.2644),
            ("before the start of every bone", (-1, -1, 0), -90, -45),
        ):
            with self.subTest(name):
                x, y, z = middle
                box = Box((x - 1, y - 2, z - 2), (x + 1, y + 2, z + 2))
                camera = sheet.outside(body(arm, {"watch": box}), "watch")
                self.assertEqual(camera.target, middle)
                self.assertEqual(camera.height, 18)
                self.assertAlmostEqual(camera.azimuth, azimuth, 4)
                self.assertAlmostEqual(camera.elevation, elevation, 4)


class PageTest(unittest.TestCase):
    def test_a_page_is_as_long_as_its_rows(self) -> None:
        cell = Cell("", PLAIN, (), {})
        for count, rows in ((1, 1), (4, 1), (5, 2)):
            with self.subTest(count=count):
                self.assertEqual(Page("", Grid(4, 100), (cell,) * count).tall, 92 + rows * 164)

    def test_the_sheet_lists_every_page_in_order(self) -> None:
        shown = body(outfits=wardrobe(wears=["hat"]), props={"flag": {"hand": "gripping"}})
        pages = sheet.pages(shown)
        joints = [
            ("Limits of the trunk, in degrees", Grid(6, 296), 30),
            (f"Limits of the arms, {MIRRORED}", Grid(6, 296), 20),
            (f"Limits of the hands, {MIRRORED}", Grid(4, 296), 6),
            (f"Limits of the fingers, {MIRRORED}", Grid(4, 296), 14),
            (f"Limits of the legs, {MIRRORED}", Grid(6, 296), 8),
            (f"Limits of the feet, {MIRRORED}", Grid(6, 296), 6),
        ]
        self.assertEqual(
            [(page.title, page.grid, len(page.cells)) for page in pages],
            [
                ("Views", Grid(4, 760), 4),
                ("Expressions", Grid(6, 296), 5),
                ("Mouth shapes", Grid(6, 296), 9),
                ("Eyes", Grid(6, 296), 8),
                ("Hand shapes, of the right and the left hand", Grid(2, 300), 4),
                ("Things to hold, in both hands", Grid(2, 440), 2),
                ("Always worn", Grid(4, 440), 1),
                ("Outfits", Grid(4, 440), 4),
                ("Accessories", Grid(4, 440), 4),
                *(
                    (f"{title}, outfit {outfit}", grid, count)
                    for outfit in ("plain", "winter")
                    for title, grid, count in joints
                ),
            ],
        )
        written = "".join(page.title + "".join(cell.label for cell in page.cells) for page in pages)
        self.assertEqual(glyphs.missing(written), [])

    def test_a_page_with_nothing_on_it_is_left_out(self) -> None:
        bare = wearing(plain=["tunic"]) | {"accessories": {}}
        titles = [page.title for page in sheet.pages(body(outfits=bare))]
        self.assertEqual(titles[4:6], ["Hand shapes, of the right and the left hand", "Outfits"])
        self.assertEqual(titles[6], "Limits of the trunk, in degrees, outfit plain")

    def test_the_joints_turn_in_the_clothes_of_every_outfit(self) -> None:
        pages = sheet.pages(body())
        for outfit, groups in (("plain", PLAIN), ("winter", WINTER)):
            with self.subTest(outfit=outfit):
                turned = [page for page in pages if page.title.endswith(f", outfit {outfit}")]
                self.assertEqual(len(turned), 6)
                self.assertEqual({cell.groups for page in turned for cell in page.cells}, {groups})

    def test_the_views_go_around_the_standing_character(self) -> None:
        self.assertEqual(
            sheet.views(body()).cells,
            tuple(
                Cell(name, PLAIN, (Camera((0, 2.5, 0), 6, azimuth),), STANDING)
                for name, azimuth in (
                    ("front", 0),
                    ("halfway between front and side", 45),
                    ("side", 90),
                    ("back", 180),
                )
            ),
        )

    def test_expressions_mouths_and_eyes_are_seen_up_close(self) -> None:
        expressions = {
            "calm": {},
            "tired": {"eyes": "half"},
            "happy": {"brows": "happy", "eyes": "wide", "mouth": "happy"},
        }
        shown = body(expressions=expressions)
        pages = sheet.faces(shown)
        self.assertEqual(
            [[(cell.label, cell.shapes) for cell in page.cells] for page in pages],
            [
                [
                    ("calm", ()),
                    ("tired", ("eyes/half",)),
                    ("happy", ("brows/happy", "eyes/wide", "mouth/happy")),
                ],
                [*((letter.upper(), (f"mouth/{letter}",)) for letter in "abcdefgh"), ("X", ())],
                [
                    ("eyes open", ()),
                    ("eyes closed", ("eyes/closed",)),
                    ("eyes half", ("eyes/half",)),
                    ("eyes wide", ("eyes/wide",)),
                    ("look left", ("look/left",)),
                    ("look right", ("look/right",)),
                    ("look up", ("look/up",)),
                    ("look down", ("look/down",)),
                ],
            ],
        )
        for page in pages:
            for cell in page.cells:
                with self.subTest(cell.label):
                    self.assertEqual(cell.groups, PLAIN)
                    self.assertEqual(cell.cameras, sheet.face(shown))
                    self.assertEqual(cell.turns, STANDING)

    def test_every_hand_shape_is_seen_from_the_front_and_the_palm(self) -> None:
        hand = {"thumb": 1, "index": 2, "middle": 3, "little": 4}
        relaxed = {"thumb": 5, "index": 10, "middle": 15, "little": 20}
        shapes = {"wave": hand, "open": hand, "gripping": hand, "pointing": hand}
        page = sheet.hand_shapes(body(hands=shapes | {"relaxed": relaxed}))
        self.assertEqual(
            [cell.label for cell in page.cells],
            ["relaxed", "open", "pointing", "gripping", "wave"],
        )
        right, left = Camera((-4, 1, 0), 6, 0), Camera((4, 1, 0), 6, 0)
        palms = Camera((-4, 1, 0), 6, 40), Camera((4, 1, 0), 6, -40)
        for cell in page.cells:
            self.assertEqual(cell.groups, PLAIN)
            self.assertEqual(cell.cameras, (right, *palms, left))
        self.assertEqual(page.cells[0].turns, RELAXED)
        self.assertEqual(page.cells[-1].turns["leftIndex1"], (0, 0, -2, 0))

    def test_a_thing_to_hold_is_seen_in_both_hands_and_with_the_forearms_forward(self) -> None:
        hands = definition()["hands"] | {"flat": {"thumb": 1, "index": 2, "middle": 3, "little": 4}}
        shown = body(hands=hands, props={"flag": {"hand": "flat"}, "cup": {"hand": "relaxed"}})
        page = sheet.props(shown)
        self.assertEqual(
            [(cell.label, cell.holds) for cell in page.cells],
            [
                (f"{name}{view}", {"left": name, "right": name})
                for name in ("flag", "cup")
                for view in ("", ", forearms forward")
            ],
        )
        self.assertEqual({cell.groups for cell in page.cells}, {PLAIN})
        close, forward = page.cells[:2]
        self.assertEqual(close.cameras, sheet.hand_shapes(shown).cells[0].cameras)
        self.assertEqual(close.turns.keys(), RELAXED.keys())
        self.assertEqual(close.turns["leftIndex1"], (0, 0, -2, 0))
        self.assertEqual(forward.cameras, (Camera((0, 2.5, 0), 6, 0), Camera((0, 2.5, 0), 6, 45)))
        self.assertEqual(
            forward.turns,
            STANDING
            | close.turns
            | {"leftLowerArm": (-90, 0, 0, 0), "rightLowerArm": (-90, 0, 0, 0)},
        )
        self.assertEqual(page.cells[2].turns, RELAXED)

    def test_what_is_always_worn_is_shown_in_the_first_outfit_that_leaves_it(self) -> None:
        box = Box((0, 0, 0), (1, 1, 1))
        outfits = wardrobe(
            wears=["watch", "ring", "belt"],
            outfits={
                "coat": {"shows": ["coat"], "covers": ["watch", "belt"], "accessories": ["hat"]},
                "shirt": {"shows": ["tunic"], "covers": ["belt"], "accessories": []},
                "swim": {"shows": [], "covers": ["belt"], "accessories": []},
            },
            accessories={"hat": {"shows": ["hat"], "hides": ["ring"]}},
        )
        worn = body(boxes=dict.fromkeys(("watch", "ring"), box), outfits=outfits)
        coat, shirt = frozenset({"body", "coat", "ring"}), frozenset({"tunic", "watch", "ring"})
        self.assertEqual(
            sheet.always_worn(worn).cells,
            (
                Cell("watch, outfit shirt", shirt | {"body"}, (sheet.outside(worn, "watch"),), {}),
                Cell("ring, outfit coat", coat, (sheet.outside(worn, "ring"),), {}),
            ),
        )

    def test_every_outfit_is_seen_from_the_front_and_the_back(self) -> None:
        boxes = BOXES | {"hat": Box((-1, 4, -1), (1, 10, 1))}
        self.assertEqual(
            sheet.outfits(body(boxes=boxes)).cells,
            tuple(
                Cell(f"{name}, {side}", groups, (Camera((0, top / 2, 0), room, azimuth),), STANDING)
                for name, groups, top, room in (("plain", PLAIN, 5, 6), ("winter", WINTER, 10, 12))
                for side, azimuth in (("front", 0), ("back", 180))
            ),
        )

    def test_every_accessory_is_seen_alone_with_every_outfit(self) -> None:
        accessories = {
            "hat": {"shows": ["hat"], "hides": []},
            "cape": {"shows": ["cape"], "hides": ["tunic"]},
        }
        page = sheet.accessories(body(outfits=wardrobe(accessories=accessories)))
        self.assertEqual(
            [(cell.label, sorted(cell.groups)) for cell in page.cells],
            [
                (f"{name} with {outfit}, {side}", ["body", *groups])
                for name, outfit, groups in (
                    ("hat", "plain", ["hat", "tunic"]),
                    ("hat", "winter", ["coat", "hat", "tunic"]),
                    ("cape", "plain", ["cape"]),
                    ("cape", "winter", ["cape", "coat"]),
                )
                for side in ("front", "back")
            ],
        )


class JointTest(unittest.TestCase):
    def test_every_joint_is_shown_at_both_of_its_limits(self) -> None:
        shown: dict[tuple[str, str], list[float]] = {}
        for page in sheet.joints(body()):
            for cell in page.cells:
                for bone, turned in cell.turns.items():
                    ((axis, degrees),) = [
                        (axis, degrees)
                        for axis, degrees in zip(("x", "y", "z", "twist"), turned, strict=True)
                        if f" {axis} " in cell.label
                    ]
                    self.assertEqual(sum(map(abs, turned)), abs(degrees))
                    shown.setdefault((bone, axis), []).append(degrees)
        self.assertEqual(
            {joint: sorted(limits) for joint, limits in shown.items()},
            {
                (name, axis): sorted(span)
                for name, bone in BONES.items()
                for axis, span in (
                    ("x", bone.x),
                    ("y", bone.y),
                    ("z", bone.z),
                    ("twist", bone.twist),
                )
                if span != FIXED
            },
        )

    def test_a_label_names_the_bone_the_axis_and_the_degrees_of_the_left_side(self) -> None:
        trunk, arms, hands, fingers, legs, feet = sheet.joints(body())
        self.assertEqual(
            [cell.label for cell in trunk.cells[:4]],
            ["hips x -30°", "hips x 30°", "hips y -45°", "hips y 45°"],
        )
        self.assertEqual(trunk.cells[0].turns, {"hips": (-30, 0, 0, 0)})
        self.assertEqual(
            [cell.label for cell in legs.cells[-2:]], ["LowerLeg x 0°", "LowerLeg x 135°"]
        )
        self.assertEqual(arms.cells[-1].label, "LowerArm twist 80°")
        self.assertEqual(
            arms.cells[-1].turns, {"leftLowerArm": (0, 0, 0, 80), "rightLowerArm": (0, 0, 0, -80)}
        )
        self.assertEqual(
            feet.cells[0].turns, {"leftFoot": (-45, 0, 0, 0), "rightFoot": (-45, 0, 0, 0)}
        )
        named = [
            cell.label.split()[0]
            for page in (arms, hands, fingers, legs, feet)
            for cell in page.cells
        ]
        self.assertEqual(list(dict.fromkeys(named)), list(LIMBS))
        self.assertEqual({cell.groups for page in (trunk, arms) for cell in page.cells}, {PLAIN})

    def test_a_camera_stands_where_the_axis_shows_best(self) -> None:
        shown = body()
        trunk, arms, hands, fingers, legs, feet = sheet.joints(shown)
        self.assertEqual(
            [cell.cameras for cell in trunk.cells[:6]],
            [(Camera((0, 2.5, 0), 6, azimuth),) for azimuth in (60, 60, 30, 30, 0, 0)],
        )
        self.assertEqual(arms.cells[0].cameras, (Camera((0, 3.1, 0), 4.3, 30),))
        self.assertEqual(arms.cells[-1].cameras, (Camera((0, 3.1, 0), 4.3, 20),))
        self.assertEqual(hands.cells[0].cameras, sheet.hands(shown, 60))
        self.assertEqual({cell.cameras for cell in fingers.cells}, {sheet.hands(shown, -40)})
        self.assertEqual(legs.cells[0].cameras, (Camera((0, 1.6500000000000001, 0), 4, 60),))
        self.assertEqual(feet.cells[0].cameras, (Camera((0, 0.5, 0.5), 2, 60),))

    def test_both_sides_have_the_same_bones(self) -> None:
        self.assertEqual(SIDES, tuple(sheet.MIRROR))


class AnimalTest(unittest.TestCase):
    shown: Body

    def setUp(self) -> None:
        self.shown = dog()

    def test_the_sheet_has_neither_hands_nor_things_to_hold(self) -> None:
        pages = sheet.pages(self.shown)
        self.assertEqual(
            [(page.title, page.grid, len(page.cells)) for page in pages],
            [
                ("Views", Grid(4, 440), 4),
                ("Expressions", Grid(4, 296), 5),
                ("Mouth shapes", Grid(4, 296), 10),
                ("Eyes", Grid(4, 296), 8),
                ("Outfits", Grid(4, 440), 4),
                ("Accessories", Grid(4, 440), 4),
                *(
                    (f"{title}, outfit {outfit}", grid, count)
                    for outfit in ("plain", "winter")
                    for title, grid, count in (
                        ("Limits of the trunk, in degrees", Grid(6, 296), 48),
                        (f"Limits of the ears, {MIRRORED}", Grid(4, 296), 6),
                        (f"Limits of the front legs, {MIRRORED}", Grid(6, 296), 16),
                        (f"Limits of the hind legs, {MIRRORED}", Grid(6, 296), 16),
                    )
                ),
            ],
        )
        self.assertEqual(pages[2].cells[-1].label, "pant")
        self.assertEqual(pages[2].cells[-1].shapes, ("mouth/pant",))
        self.assertEqual(pages[0].cells[0].turns, {})

    def test_the_picture_holds_the_whole_length_of_the_animal(self) -> None:
        self.assertEqual(self.shown.long, (-3, 5))
        self.assertEqual(self.shown.top, 5)
        whole = [(Camera((0, 2.5, 1), 9.6, azimuth),) for azimuth in (0, 45, 90, 180)]
        self.assertEqual([cell.cameras for cell in sheet.views(self.shown).cells], whole)
        self.assertEqual(body().long, (0, 0))

    def test_the_face_is_seen_from_the_front_and_beside_the_muzzle(self) -> None:
        front, beside = sheet.face(self.shown)
        self.assertEqual((front.azimuth, beside.azimuth), (0, 65))
        for camera in (front, beside):
            self.assertEqual((camera.target, camera.height), ((0, 3.96, 2.75), 8.125))
            self.assertEqual(camera.elevation, 0)

    def test_every_joint_is_seen_where_it_shows_best(self) -> None:
        trunk, ears, front, hind = sheet.animal_joints(self.shown)
        cameras = {cell.label: cell.cameras for cell in trunk.cells}
        self.assertEqual(cameras["jaw x 0°"], sheet.face(self.shown))
        self.assertEqual(cameras["tail1 x -90°"], (Camera((0, 2.5, 1), 9.6, 60),))
        self.assertEqual({cell.cameras for cell in ears.cells}, {sheet.face(self.shown)})
        self.assertEqual(front.cells[0].cameras, (Camera((0, 2.5, 1), 9.6, 60),))
        self.assertEqual(
            [
                list(dict.fromkeys(cell.label.split()[0] for cell in page.cells))
                for page in (front, hind)
            ],
            [
                ["FrontShoulder", "FrontUpper", "FrontLower", "FrontPaw"],
                ["HindUpper", "HindLower", "HindHock", "HindPaw"],
            ],
        )

    def test_a_worn_thing_is_found_at_the_bones_of_the_animal(self) -> None:
        box = Box((1, 0, 0), (3, 2, 2))
        shown = dog({"leftFrontLower": (1, 2, 1), "leftFrontPaw": (1, 0, 1)}, {"collar": box})
        self.assertEqual(sheet.outside(shown, "collar").azimuth, 90)


class DrawnTest(unittest.TestCase):
    def test_a_page_places_its_pictures_and_labels_in_a_grid(self) -> None:
        front, side = Camera((0, 1, 0), 2, 0), Camera((0, 1, 0), 2, 90)
        cells = (
            Cell("both", PLAIN, (front, side), {"head": (1, 2, 3, 4)}, ("mouth/a", "eyes/half")),
            Cell("one", WINTER, (front,), {}, shift=(1, 2, 3), holds={"left": "flag"}),
            Cell("next", PLAIN, (front,), {}),
        )
        page = Page("Some page", Grid(2, 100), cells)
        markup, nodes = sheet.drawn(3, page, Video(1, 1920, 1000))
        picture = (
            '<canvas id="page-3-{node}" class="element figure" '
            'style="left: {left}px; top: {top}px; background: #eef3f5"></canvas>'
        )
        label = (
            '<p style="position: absolute; left: {left}px; top: {top}px; width: 924px; '
            'text-align: center; font-size: 26px; line-height: 40px">{text}</p>'
        )
        self.assertEqual(
            markup,
            '<section id="page-3" class="scene" style="background: #fff; color: #222">'
            '<h1 style="position: absolute; left: 24px; top: 24px; font-size: 40px; '
            'font-weight: normal">Some page</h1>'
            + picture.format(node="0-0", left=253.5, top=142)
            + picture.format(node="0-1", left=718.5, top=142)
            + label.format(left=24, top=192, text="both")
            + picture.format(node="1-0", left=1434, top=142)
            + label.format(left=972, top=192, text="one")
            + picture.format(node="2-0", left=486, top=306)
            + label.format(left=24, top=356, text="next")
            + "</section>",
        )
        shown = [(0, [0, 0, 0, 1]), (3, [1, 0, 0, 1]), (4, [0, 0, 0, 1])]
        self.assertEqual(nodes[0], {"id": "page-3", "motion": shown})
        self.assertEqual(
            nodes[2],
            {
                "id": "page-3-0-1",
                "motion": shown,
                "stage": {
                    "view": sheet.view(side),
                    "size": (459, 100),
                    "reach": (0, 0, 1.3),
                    "cast": [
                        {
                            "model": "model/character.glb",
                            "groups": ["body", "tunic"],
                            "holds": {},
                            "motion": shown,
                            "place": [(0, (0, 0, 0))],
                            "shift": [(0, (0, 0, 0))],
                            "turns": {"head": [(0, (1, 2, 3, 4))]},
                            "shapes": {"mouth/a": [(0, 1)], "eyes/half": [(0, 1)]},
                        }
                    ],
                },
            },
        )
        self.assertIn('"size": [459, 100]', json.dumps(nodes[2]))
        stages = [node["stage"] for node in nodes[3:] if isinstance(node, dict)]
        self.assertEqual(
            [
                (stage["size"], member["groups"], member["shift"], member["holds"])
                for stage in stages
                for member in stage["cast"]
            ],
            [
                (
                    (924, 100),
                    ["body", "coat", "hat"],
                    [(0, (1, 2, 3))],
                    {"left": "model/props/flag.glb"},
                ),
                ((924, 100), ["body", "tunic"], [(0, (0, 0, 0))], {}),
            ],
        )


class RenderTest(unittest.TestCase):
    figure: Figure
    flag: Path
    page: str
    files: dict[str, bytes]
    asked: tuple[list[float], str, str]

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        document = definition(name="Doll & Co", props={"flag": {"hand": "gripping"}})
        directory = write_figure(Path(workspace.name), "doll", document)
        self.flag = directory / "model" / "props" / "flag.glb"
        self.flag.parent.mkdir()
        self.flag.write_bytes(glb(thing(), b""))
        self.figure = load_figure(directory, "doll")

    def capture(self, composition: Path, times: Sequence[float], output: Path) -> list[Path]:
        self.files = {
            path.relative_to(composition).as_posix(): path.read_bytes()
            for path in composition.rglob("*")
            if path.is_file()
        }
        self.page = self.files.pop("index.html").decode()
        self.asked = (list(times), composition.name, output.relative_to(composition.parent).name)
        output.mkdir()
        shots = [output / f"{time}.png" for time in times]
        for shot in shots:
            shot.write_bytes(shot.name.encode())
        return shots

    def test_the_composition_carries_what_it_shows(self) -> None:
        sheet.render(self.figure, self.capture)
        self.assertEqual(
            self.files,
            {name: (STATIC / name).read_bytes() for name in (*COPIED, *THREE)}
            | {
                "model/character.glb": self.figure.model.read_bytes(),
                "model/props/flag.glb": self.flag.read_bytes(),
            },
        )
        self.assertIn(import_map(), self.page)
        self.assertIn(
            'data-duration="20" data-fps="1" data-width="1920" data-height="1892"', self.page
        )
        found = re.search(r'type="application/json">(.*)</script>\n', self.page)
        raw = found[1] if found else ""
        data = json.loads(raw)
        self.assertEqual(raw, json.dumps(data, separators=(",", ":")))
        self.assertEqual((data["fps"], data["frames"]), (1, 20))
        self.assertEqual(
            [node["id"] for node in data["nodes"]],
            re.findall(r'<(?:section|canvas) id="([^"]+)"', self.page),
        )
        self.assertEqual(self.page.count("</section>\n<section"), 19)

    def test_the_sheet_embeds_one_picture_for_each_page(self) -> None:
        text = sheet.render(self.figure, self.capture)
        self.assertEqual(self.asked, ([float(n) for n in range(20)], "composition", "pages"))
        self.assertTrue(text.endswith("</svg>\n</svg>\n"))
        root = ET.fromstring(text)  # noqa: S314
        self.assertEqual(root.findtext(f"{SVG}title"), "Doll & Co")
        parts = root.findall(f"{SVG}svg")
        shown = sheet.dressed(self.figure)
        self.assertEqual(shown, Body(self.figure, read_model(self.figure.model), PLAIN))
        pages = sheet.pages(shown)
        self.assertEqual(
            [part.findtext(f"{SVG}title") for part in parts], [page.title for page in pages]
        )
        top = 0
        for number, part in enumerate(parts):
            with self.subTest(part=number):
                height = int(part.attrib["height"])
                self.assertEqual(
                    part.attrib,
                    {
                        "y": str(top),
                        "width": "1920",
                        "height": str(pages[number].tall),
                        "viewBox": f"0 0 1920 {height}",
                    },
                )
                (picture,) = part.findall(f"{SVG}image")
                encoded = base64.b64encode(f"{number}.0.png".encode()).decode()
                self.assertEqual(
                    picture.attrib,
                    {"width": "1920", "height": "1892", "href": f"data:image/png;base64,{encoded}"},
                )
                top += height
        self.assertEqual(root.attrib, {"viewBox": f"0 0 1920 {top}"})
