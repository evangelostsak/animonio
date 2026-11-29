import tempfile
import unittest
from pathlib import Path
from typing import Any

from animonio.generation.puppet.model import MAGIC, PuppetError, parse, read
from tests.unit.generation.puppet.puppets import (
    QUAD,
    binding,
    inp,
    payload,
    puppet,
    still,
    textures,
)


def named(document: dict[str, Any]) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    pending = [document["nodes"]]
    while pending:
        node = pending.pop()
        found[node["name"]] = node
        pending += node.get("children", [])
    return found


def parameters(document: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {parameter["name"]: parameter for parameter in document["param"]}


def refusal(data: bytes) -> str:
    with unittest.TestCase().assertRaises(PuppetError) as raised:
        parse(data)
    return str(raised.exception)


class ContainerTest(unittest.TestCase):
    def test_a_puppet_with_its_textures_is_read(self) -> None:
        read_back = parse(puppet())
        self.assertEqual(read_back.root.name, "Root")
        self.assertEqual(
            [parameter.name for parameter in read_back.parameters],
            ["ParamMouthOpenY", "ParamAngleZ", "ParamEyeLOpen", "ParamHairFront"],
        )
        self.assertEqual(read_back.textures, tuple(textures()))

    def test_a_file_without_the_magic_is_no_puppet(self) -> None:
        self.assertEqual(
            refusal(b"PK\x03\x04" + puppet()[4:]),
            "is not a nijilive puppet: it does not start with TRNSRTS",
        )

    def test_a_file_that_ends_early_says_where(self) -> None:
        data = puppet()
        for cut in (len(MAGIC) + 2, len(MAGIC) + 40, len(data) - 1):
            with self.subTest(cut=cut):
                self.assertEqual(
                    refusal(data[:cut]),
                    f"ends early, at byte {cut}; run animonio character rig again",
                )

    def test_the_texture_section_follows_the_puppet(self) -> None:
        data = puppet().replace(b"TEX_SECT", b"EXT_SECT")
        self.assertEqual(
            refusal(data),
            "has no texture section after its puppet; run animonio character rig again",
        )

    def test_the_texture_count_may_end_the_file(self) -> None:
        self.assertEqual(
            refusal(inp(payload(), [])),
            "part '12_torso' names a texture that the puppet does not hold; "
            "part '24_face_base' names a texture that the puppet does not hold; "
            "part '70_mouth' names a texture that the puppet does not hold; "
            "part '52_eye_closed_l' names a texture that the puppet does not hold",
        )

    def test_every_texture_is_a_png(self) -> None:
        self.assertEqual(
            refusal(inp(payload(), textures(), encoding=1)),
            "texture 0 is not a PNG image; run animonio character rig again",
        )


class PayloadTest(unittest.TestCase):
    def refused(self, document: dict[str, Any]) -> str:
        return refusal(inp(document, textures()))

    def test_a_node_kind_animonio_cannot_draw_is_named(self) -> None:
        document = payload()
        named(document)["head"]["children"][0]["type"] = "MeshGroup"
        self.assertEqual(
            self.refused(document),
            "holds a puppet that animonio cannot draw, at "
            "nodes.children.0.Node.children.1.Node.children.0: Input tag 'MeshGroup' found using "
            "'type' does not match any of the expected tags: 'Node', 'Part', 'SimplePhysics'",
        )

    def test_a_payload_that_is_no_json_is_refused(self) -> None:
        data = puppet().replace(b'{"meta"', b'["meta"', 1)
        self.assertRegex(refusal(data), r"^holds a puppet that animonio cannot draw, at its JSON: ")

    def test_parts_blend_normally_without_masks_or_tints(self) -> None:
        document = payload()
        parts = named(document)
        parts["12_torso"]["blend_mode"] = "Multiply"
        parts["24_face_base"]["masks"] = [{"source": 3, "mode": "Mask"}]
        parts["70_mouth"]["tint"] = [1.0, 0.5, 0.5]
        parts["52_eye_closed_l"]["screenTint"] = [0.0, 0.1, 0.0]
        self.assertEqual(
            self.refused(document),
            "part '12_torso' blends with Multiply, but animonio draws only Normal; "
            "part '24_face_base' is masked, which animonio cannot draw; "
            "part '70_mouth' is tinted, which animonio cannot draw; "
            "part '52_eye_closed_l' is tinted, which animonio cannot draw",
        )

    def test_a_mesh_has_a_texture_point_per_vertex_and_triangles_of_its_vertices(self) -> None:
        document = payload()
        parts = named(document)
        parts["12_torso"]["mesh"]["uvs"] = [0.0, 0.0, 1.0, 0.0]
        parts["24_face_base"]["mesh"]["verts"].append(1.0)
        parts["70_mouth"]["mesh"]["indices"] = [*QUAD, 4, 0, 1]
        parts["52_eye_closed_l"]["mesh"]["indices"] = [0, 1, -1]
        self.assertEqual(
            self.refused(document),
            "part '12_torso' has 2 texture points for 4 vertices; "
            "part '24_face_base' has 4 texture points for 4 vertices; "
            "part '70_mouth' has triangles that name no vertex of its mesh; "
            "part '52_eye_closed_l' has triangles that name no vertex of its mesh",
        )

    def test_a_mesh_whose_indices_do_not_form_triangles_is_refused(self) -> None:
        document = payload()
        named(document)["12_torso"]["mesh"]["indices"] = [0, 1]
        self.assertEqual(
            self.refused(document), "part '12_torso' has triangles that name no vertex of its mesh"
        )

    def test_every_part_names_a_texture_of_the_puppet(self) -> None:
        document = payload()
        parts = named(document)
        parts["12_torso"]["textures"] = [4]
        parts["24_face_base"]["textures"] = [-1]
        parts["70_mouth"]["textures"] = []
        self.assertEqual(
            self.refused(document),
            "part '12_torso' names a texture that the puppet does not hold; "
            "part '24_face_base' names a texture that the puppet does not hold; "
            "part '70_mouth' names a texture that the puppet does not hold",
        )

    def test_axis_points_rise_within_0_and_1_over_a_range(self) -> None:
        for axis in (
            [],
            [0.5, 0.0],
            [-0.1, 1.0],
            [0.0, 1.5],
            [0.0, 0.5, 1.5],
            [0.0, 0.5, 0.5, 1.0],
        ):
            document = payload()
            parameters(document)["ParamHairFront"]["axis_points"][0] = axis
            with self.subTest(axis=axis):
                self.assertEqual(
                    self.refused(document),
                    "parameter 'ParamHairFront' has axis points outside 0 to 1 or not rising",
                )
        document = payload()
        parameters(document)["ParamHairFront"]["max"] = [-1.0, 0.0]
        self.assertEqual(
            self.refused(document),
            "parameter 'ParamHairFront' has no range between its minimum and maximum",
        )

    def test_only_the_first_number_of_a_range_counts(self) -> None:
        document = payload()
        parameters(document)["ParamHairFront"] |= {"min": [-1.0, 2.0], "max": [1.0, 2.0]}
        hair = parse(inp(document, textures())).parameters[3]
        self.assertEqual((hair.min, hair.max), ((-1.0, 2.0), (1.0, 2.0)))

    def test_bindings_drive_drawn_nodes_that_can_take_them(self) -> None:
        document = payload()
        bound = parameters(document)
        bound["ParamMouthOpenY"]["bindings"][0]["node"] = 42
        bound["ParamAngleZ"]["bindings"][0]["node"] = 8
        bound["ParamEyeLOpen"]["bindings"][0]["node"] = 2
        bound["ParamHairFront"]["bindings"] = [binding(7, "deform", [still(4)] * 3)]
        self.assertEqual(
            self.refused(document),
            "parameter 'ParamMouthOpenY' binds deform of node 42, which is not drawn; "
            "parameter 'ParamAngleZ' binds transform.r.z of node 8, which is not drawn; "
            "parameter 'ParamEyeLOpen' binds opacity of 'head', which is not a part; "
            "parameter 'ParamHairFront' binds deform of 'body', which is not a part",
        )

    def test_bindings_hold_a_set_value_per_axis_point(self) -> None:
        document = payload()
        bound = parameters(document)
        bound["ParamMouthOpenY"]["bindings"][0]["values"].pop()
        bound["ParamAngleZ"]["bindings"][0]["values"][1].append(0.0)
        bound["ParamEyeLOpen"]["bindings"][0]["isSet"][1] = [False]
        self.assertEqual(
            self.refused(document),
            "parameter 'ParamMouthOpenY' binds '70_mouth' with values for other axis points; "
            "parameter 'ParamAngleZ' binds 'head' with values for other axis points; "
            "parameter 'ParamEyeLOpen' leaves keyforms of '52_eye_closed_l' unset, "
            "which animonio cannot draw",
        )

    def test_deforms_move_every_vertex_of_their_part_by_two_numbers(self) -> None:
        for cell in (
            [[0.0, 0.0]] * 3,
            [[0.0, 0.0]] * 3 + [[0.0]],
            [[0.0, 0.0]] * 3 + [[0.0, "1"]],
            [[0.0, 0.0]] * 3 + [[0.0, True]],
            [[0.0, 0.0]] * 3 + ["0, 0"],
            "none",
        ):
            document = payload()
            parameters(document)["ParamMouthOpenY"]["bindings"][0]["values"][1] = [cell]
            with self.subTest(cell=cell):
                self.assertEqual(
                    self.refused(document),
                    "parameter 'ParamMouthOpenY' moves another number of vertices than "
                    "'70_mouth' has",
                )

    def test_transforms_and_opacities_are_bound_to_numbers(self) -> None:
        for value in ("0.3", None, [0.3], True):
            document = payload()
            parameters(document)["ParamAngleZ"]["bindings"][0]["values"][2] = [value]
            with self.subTest(value=value):
                self.assertEqual(
                    self.refused(document),
                    "parameter 'ParamAngleZ' binds transform.r.z of 'head' to a non-number",
                )

    def test_integers_are_numbers_too(self) -> None:
        document = payload()
        parameters(document)["ParamAngleZ"]["bindings"][0]["values"][1] = [0]
        parameters(document)["ParamMouthOpenY"]["bindings"][0]["values"][1] = [[[0, 1]] * 4]
        self.assertEqual(parse(inp(document, textures())).root.name, "Root")


class ReadTest(unittest.TestCase):
    def test_an_unreadable_puppet_says_why(self) -> None:
        with self.assertRaises(PuppetError) as raised:
            read(Path("/nonexistent/model.inp"))
        self.assertEqual(str(raised.exception), "cannot be read: No such file or directory")

    def test_a_puppet_file_is_read(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "model.inp"
            path.write_bytes(puppet())
            self.assertEqual(read(path), parse(puppet()))
