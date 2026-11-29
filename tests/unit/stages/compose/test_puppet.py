import io
import json
import unittest
from typing import Any

from PIL import Image

from animonio.generation.puppet.model import Puppet, parse
from animonio.spec.models import Turn
from animonio.stages.compose.inputs import ComposeError
from animonio.stages.compose.puppet import (
    Acting,
    binding,
    blinking,
    breathing,
    crop,
    ease,
    flatten,
    model,
    mouth,
    rounded,
    tracks,
    turning,
)
from animonio.stages.compose.schedule import Schedule
from animonio.stages.compose.tracks import Spoken
from tests.unit.generation.puppet.puppets import inp, part, payload, puppet, texture, textures

TURNED = Turn(head_yaw=-10, body_roll=5)


def rest(name: str) -> list[tuple[int, float]]:
    return [(0, 0.0)] if name != "ParamAngleX" else [(0, 10.0)]


def pixels(data: bytes) -> tuple[tuple[int, int], list[Any]]:
    with Image.open(io.BytesIO(data)) as image:
        return image.size, list(image.convert("RGBA").get_flattened_data())


def sample(document: dict[str, Any] | None = None) -> Puppet:
    return parse(inp(payload() if document is None else document, textures()))


class RoundingTest(unittest.TestCase):
    def test_values_keep_their_places_and_never_print_a_negative_zero(self) -> None:
        self.assertEqual(rounded([1.236, -0.004, 2.0], 2), [1.24, 0.0, 2.0])
        self.assertEqual(json.dumps(rounded([-0.00004, -0.00001], 4)), "[0.0, 0.0]")


class CropTest(unittest.TestCase):
    def test_a_texture_is_cut_to_its_texture_points_with_a_pixel_to_spare(self) -> None:
        data = texture((8, 8), (2, 2, 6, 6), "#ff0000")
        cut, uvs = crop(data, [0.25, 0.25, 0.75, 0.25, 0.75, 0.75, 0.25, 0.75], "mia@v1")
        size, colours = pixels(cut)
        self.assertEqual(size, (6, 6))
        self.assertEqual(colours[0], (0, 0, 0, 0))
        self.assertEqual(colours[7], (255, 0, 0, 255))
        self.assertEqual(
            uvs,
            [0.166667, 0.166667, 0.833333, 0.166667, 0.833333, 0.833333, 0.166667, 0.833333],
        )

    def test_a_cut_stays_inside_the_texture(self) -> None:
        data = texture((4, 2), (0, 0, 4, 2), "#00ff00")
        cut, uvs = crop(data, [0.0, 0.0, 1.0, 0.0, 1.0, 1.0], "mia@v1")
        self.assertEqual(pixels(cut)[0], (4, 2))
        self.assertEqual(uvs, [0.0, 0.0, 1.0, 0.0, 1.0, 1.0])

    def test_texture_points_on_one_spot_keep_a_pixel(self) -> None:
        data = texture((4, 4), (0, 0, 4, 4), "#0000ff")
        cut, uvs = crop(data, [1.0, 1.0, 1.0, 1.0], "mia@v1")
        self.assertEqual(pixels(cut)[0], (1, 1))
        self.assertEqual(uvs, [1.0, 1.0, 1.0, 1.0])

    def test_texture_points_beyond_the_texture_keep_its_nearest_pixel(self) -> None:
        data = texture((4, 4), (0, 0, 1, 1), "#ff0000")
        cut, uvs = crop(data, [-0.5, -0.5, -0.25, -0.25], "mia@v1")
        self.assertEqual(pixels(cut), ((1, 1), [(255, 0, 0, 255)]))
        self.assertEqual(uvs, [-2.0, -2.0, -1.0, -1.0])
        data = texture((4, 4), (3, 3, 4, 4), "#0000ff")
        cut, uvs = crop(data, [1.25, 1.5, 1.5, 1.25], "mia@v1")
        self.assertEqual(pixels(cut), ((1, 1), [(0, 0, 255, 255)]))
        self.assertEqual(uvs, [2.0, 3.0, 3.0, 2.0])

    def test_a_texture_that_is_no_image_is_refused(self) -> None:
        with self.assertRaises(ComposeError) as raised:
            crop(b"not a png", [0.0, 0.0], "mia@v1")
        self.assertEqual(
            str(raised.exception),
            "mia@v1 has a texture that is no PNG image; run animonio character rig again",
        )


class FlattenTest(unittest.TestCase):
    def test_nodes_come_parents_first_and_parts_back_to_front(self) -> None:
        nodes, drawn, indices = flatten(sample().root)
        self.assertEqual([node["parent"] for node in nodes], [-1, 0, 1, 1, 3, 3, 3])
        self.assertEqual(indices, {1: 0, 7: 1, 3: 2, 2: 3, 4: 4, 5: 5, 6: 6})
        self.assertEqual(
            [(part.name, node) for part, node in drawn],
            [("12_torso", 2), ("24_face_base", 4), ("52_eye_closed_l", 6), ("70_mouth", 5)],
        )
        self.assertEqual(
            nodes[3],
            {"parent": 1, "trans": [0.0, -100.0], "rot": [0.0, 0.0, 0.0], "scale": [1.0, 1.0]},
        )

    def test_a_node_sorts_with_the_sum_of_its_depths(self) -> None:
        document = payload()
        document["nodes"]["children"][0]["children"][1]["zsort"] = -30.0
        _, drawn, _ = flatten(sample(document).root)
        self.assertEqual(
            [part.name for part, _ in drawn],
            ["12_torso", "24_face_base", "52_eye_closed_l", "70_mouth"],
        )
        document["nodes"]["children"][0]["children"][1]["zsort"] = 30.0
        _, drawn, _ = flatten(sample(document).root)
        self.assertEqual(
            [part.name for part, _ in drawn],
            ["24_face_base", "12_torso", "52_eye_closed_l", "70_mouth"],
        )

    def test_parts_of_equal_depth_keep_the_order_of_the_tree(self) -> None:
        document = payload()
        for child in document["nodes"]["children"][0]["children"][1]["children"]:
            child["zsort"] = -5.0
        _, drawn, _ = flatten(sample(document).root)
        self.assertEqual(
            [part.name for part, _ in drawn],
            ["24_face_base", "70_mouth", "52_eye_closed_l", "12_torso"],
        )

    def test_the_children_of_a_part_come_right_after_it(self) -> None:
        document = payload()
        torso = document["nodes"]["children"][0]["children"][0]
        torso["children"] = [part(9, "13_belt", (300.0, -400.0, 700.0, -350.0), 0, zsort=-1.0)]
        _, drawn, indices = flatten(sample(document).root)
        self.assertEqual(indices, {1: 0, 7: 1, 3: 2, 9: 3, 2: 4, 4: 5, 5: 6, 6: 7})
        self.assertEqual(
            [part.name for part, _ in drawn],
            ["12_torso", "13_belt", "24_face_base", "52_eye_closed_l", "70_mouth"],
        )

    def test_a_disabled_root_draws_nothing(self) -> None:
        document = payload()
        document["nodes"]["enabled"] = False
        self.assertEqual(flatten(sample(document).root), ([], [], {}))

    def test_disabled_nodes_and_their_children_are_left_out(self) -> None:
        document = payload()
        document["nodes"]["children"][0]["children"][1]["enabled"] = False
        nodes, drawn, indices = flatten(sample(document).root)
        self.assertEqual([part.name for part, _ in drawn], ["12_torso"])
        self.assertEqual(indices, {1: 0, 7: 1, 3: 2})
        self.assertEqual(len(nodes), 3)

    def test_transforms_keep_their_places(self) -> None:
        document = payload()
        document["nodes"]["transform"] = {
            "trans": [1.234, -5.678, 9.0],
            "rot": [0.12345, -0.00001, 1.0],
            "scale": [1.00006, 0.5],
        }
        nodes, _, _ = flatten(sample(document).root)
        self.assertEqual(
            nodes[0],
            {
                "parent": -1,
                "trans": [1.23, -5.68],
                "rot": [0.1235, 0.0, 1.0],
                "scale": [1.0001, 0.5],
            },
        )


class BindingTest(unittest.TestCase):
    def test_deforms_and_opacities_drive_drawn_parts(self) -> None:
        converted = model(sample(), "mia@v1")[0]["params"]
        self.assertEqual(
            converted,
            {
                "ParamMouthOpenY": {
                    "min": 0.0,
                    "max": 1.0,
                    "default": 0.0,
                    "axis": [0.0, 1.0],
                    "bindings": [
                        {
                            "target": 3,
                            "kind": "deform",
                            "values": [[0.0] * 8, [0.0, 0.0, 0.0, 0.0, 0.0, 20.0, 0.0, 20.0]],
                        }
                    ],
                },
                "ParamAngleZ": {
                    "min": -30.0,
                    "max": 30.0,
                    "default": 0.0,
                    "axis": [0.0, 0.5, 1.0],
                    "bindings": [{"target": 3, "kind": "r.z", "values": [-0.35, 0.0, 0.35]}],
                },
                "ParamEyeLOpen": {
                    "min": 0.0,
                    "max": 1.0,
                    "default": 1.0,
                    "axis": [0.0, 1.0],
                    "bindings": [{"target": 2, "kind": "opacity", "values": [1.0, 0.0]}],
                },
                "ParamHairFront": {
                    "min": -1.0,
                    "max": 1.0,
                    "default": 0.0,
                    "axis": [0.0, 0.5, 1.0],
                    "bindings": [],
                },
            },
        )

    def test_values_keep_their_places(self) -> None:
        document = payload()
        bound = {parameter["name"]: parameter for parameter in document["param"]}
        bound["ParamAngleZ"]["bindings"][0]["values"] = [[-0.123456], [0.0], [0.000001]]
        cell = [[1.234, -5.678], [0.0, 0.0], [0.0, 0.0], [0.0, 0.001]]
        bound["ParamMouthOpenY"]["bindings"][0]["values"][1] = [cell]
        converted = model(sample(document), "mia@v1")[0]["params"]
        self.assertEqual(converted["ParamAngleZ"]["bindings"][0]["values"], [-0.1235, 0.0, 0.0])
        self.assertEqual(
            converted["ParamMouthOpenY"]["bindings"][0]["values"][1],
            [1.23, -5.68, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        )

    def test_bindings_of_nodes_that_are_not_drawn_are_dropped(self) -> None:
        item = sample().parameters[0].bindings[0]
        self.assertIsNone(binding(item, {}, {5: 0}))
        rotation = sample().parameters[1].bindings[0]
        self.assertIsNone(binding(rotation, {2: 0}, {}))
        self.assertEqual(
            binding(rotation, {}, {2: 7}),
            {"target": 7, "kind": "r.z", "values": [-0.35, 0.0, 0.35]},
        )


class ModelTest(unittest.TestCase):
    def test_parts_carry_their_mesh_texture_and_opacity_in_drawing_order(self) -> None:
        document = payload()
        torso = document["nodes"]["children"][0]["children"][0]
        torso["mesh"]["verts"][0] = 300.126
        torso["opacity"] = 0.123456
        data, images = model(sample(document), "mia@v1")
        self.assertEqual(data["units"], 1000.0)
        self.assertEqual(len(data["nodes"]), 7)
        parts = data["parts"]
        self.assertEqual(
            [(part["node"], part["texture"]) for part in parts],
            [
                (2, "textures/0.png"),
                (4, "textures/1.png"),
                (6, "textures/2.png"),
                (5, "textures/3.png"),
            ],
        )
        self.assertEqual(parts[0]["verts"][:2], [300.13, -600.0])
        self.assertEqual(parts[0]["opacity"], 0.1235)
        self.assertEqual(parts[0]["indices"], [0, 1, 2, 0, 2, 3])
        self.assertEqual(parts[1]["uvs"], [0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0, 1.0])
        self.assertEqual([pixels(image)[0] for image in images], [(8, 8)] * 4)
        self.assertEqual(pixels(images[3])[1][4 * 8 + 3], (204, 51, 51, 255))
        self.assertEqual(json.loads(json.dumps(data)), data)

    def test_the_test_puppet_round_trips(self) -> None:
        self.assertEqual(model(parse(puppet()), "mia@v1")[0], model(sample(), "mia@v1")[0])


class TrackTest(unittest.TestCase):
    timing = Schedule(blinks=((5, 7), (20, 22)), period=4.0, phase=0.0)

    def test_the_mouth_opens_and_forms_each_rhubarb_shape_and_rests_between_lines(self) -> None:
        shapes = tuple((index / 10, shape) for index, shape in enumerate("ABCDEFGHX"))
        lines = [Spoken(10, 30, shapes), Spoken(40, 50, ((0.0, "D"),))]
        keys = mouth(lines, 10)
        self.assertEqual(
            keys["ParamMouthOpenY"],
            [
                (0, 0.0),
                (11, 0.2),
                (12, 0.5),
                (13, 1.0),
                (14, 0.5),
                (15, 0.25),
                (16, 0.1),
                (17, 0.4),
                (18, 0.0),
                (40, 1.0),
                (50, 0.0),
            ],
        )
        self.assertEqual(
            keys["ParamMouthForm"],
            [
                (0, 0.0),
                (12, 0.2),
                (13, 0.3),
                (14, -0.4),
                (15, -1.0),
                (16, 0.4),
                (17, 0.2),
                (18, 0.0),
                (40, 0.3),
                (50, 0.0),
            ],
        )

    def test_both_eyes_close_for_every_blink(self) -> None:
        expected = [(0, 1.0), (5, 0.0), (7, 1.0), (20, 0.0), (22, 1.0)]
        self.assertEqual(
            blinking(self.timing), {"ParamEyeLOpen": expected, "ParamEyeROpen": expected}
        )

    def test_breath_rises_and_falls_with_the_schedule_while_the_puppet_is_shown(self) -> None:
        self.assertEqual(
            breathing(self.timing, 2, 5, 10),
            {"ParamBreath": [(0, 0.0), (2, 0.6545), (3, 0.727), (4, 0.7939)]},
        )

    def test_turns_ease_in_and_out(self) -> None:
        self.assertEqual([ease(0.0), ease(0.25), ease(0.5), ease(1.0)], [0.0, 0.15625, 0.5, 1.0])

    def test_the_puppet_eases_to_each_turn_over_four_tenths_of_a_second(self) -> None:
        switches = [(20, TURNED), (40, Turn())]
        keys = turning(Turn(head_yaw=10), switches, 10)
        self.assertEqual(
            keys["ParamAngleX"],
            [
                (0, 10.0),
                (20, 6.875),
                (21, 0.0),
                (22, -6.875),
                (23, -10.0),
                (40, -8.4375),
                (41, -5.0),
                (42, -1.5625),
                (43, 0.0),
            ],
        )
        self.assertEqual(
            keys["ParamBodyAngleZ"],
            [
                (0, 0.0),
                (20, 0.7812),
                (21, 2.5),
                (22, 4.2188),
                (23, 5.0),
                (40, 4.2188),
                (41, 2.5),
                (42, 0.7812),
                (43, 0.0),
            ],
        )
        for name in ("ParamAngleY", "ParamAngleZ", "ParamBodyAngleX", "ParamBodyAngleY"):
            self.assertEqual(keys[name], [(0, 0.0)])

    def test_a_turn_at_a_low_frame_rate_takes_one_frame(self) -> None:
        self.assertEqual(
            turning(Turn(), [(3, Turn(head_pitch=8))], 1)["ParamAngleY"], [(0, 0.0), (3, 8.0)]
        )

    def test_only_parameters_the_puppet_has_get_a_track(self) -> None:
        acting = Acting([Spoken(10, 20, ((0.0, "C"),))], self.timing, (2, 4), Turn(head_yaw=10), [])
        keys = tracks(
            {"ParamMouthForm", "ParamEyeROpen", "ParamBreath", "ParamAngleX", "ParamCheek"},
            acting,
            10,
        )
        self.assertEqual(
            keys,
            {
                "ParamMouthForm": [(0, 0.0), (10, 0.2), (20, 0.0)],
                "ParamEyeROpen": [(0, 1.0), (5, 0.0), (7, 1.0), (20, 0.0), (22, 1.0)],
                "ParamBreath": [(0, 0.0), (2, 0.6545), (3, 0.727)],
                "ParamAngleX": rest("ParamAngleX"),
            },
        )
