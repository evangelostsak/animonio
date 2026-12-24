import struct
import unittest
from typing import TYPE_CHECKING

from animonio.character.figure.contract import BONES, SHAPES
from animonio.character.figure.glb import NO_CHARACTER, NOT_GLB, Box, GlbError, Model, read
from tests.unit.character.figure.glbs import (
    BLENDER,
    Data,
    add_mesh,
    binary,
    glb,
    model,
    place,
    skeleton,
)

if TYPE_CHECKING:
    from collections.abc import Callable

LOW = (0, 0, 0)
HIGH = (1, 1, 1)


def loaded(document: Data) -> Model:
    return read(glb(document, binary()))


def empty_json(length: int) -> bytes:
    return (b"glTF" + struct.pack("<III", 2, length, 0) + b"JSON")[:length]


class ReadTest(unittest.TestCase):
    def refusal(self, data: bytes) -> str:
        with self.assertRaises(GlbError) as raised:
            read(data)
        return str(raised.exception)

    def test_a_model_is_read_with_its_bones_shapes_and_groups(self) -> None:
        self.assertEqual(
            loaded(model()),
            Model(
                blender=BLENDER,
                bones={name: place(position) for position, name in enumerate(BONES)},
                shapes=frozenset(SHAPES),
                triangles={"body": 30, "tunic": 5, "coat": 6, "hat": 7},
                boxes={
                    "body": Box((-2, 0, -3), (1, 3, 2)),
                    "tunic": Box((-1.5, 0.5, -1), (1.5, 1.5, 1)),
                    "coat": Box((-1.5, 0.25, -1), (1.5, 1.5, 1)),
                    "hat": Box((-1, 2, -1), (1, 4, 1)),
                },
                problems=(),
            ),
        )

    def test_every_primitive_of_a_mesh_counts(self) -> None:
        document = skeleton()
        add_mesh(document, "body", 10, (0, 0, 0), (1, 1, 1))
        add_mesh(document, "hat", 7, (-4, -5, -6), (0, 0, 9))
        document["meshes"][0]["primitives"] += document["meshes"][1]["primitives"]
        found = loaded(document)
        self.assertEqual(found.triangles, {"body": 17, "hat": 7})
        self.assertEqual(found.boxes["body"], Box((-4, -5, -6), (1, 1, 9)))

    def test_bones_of_every_skin_are_found(self) -> None:
        document = model()
        first = document["skins"][0]["joints"]
        document["skins"] = [
            {"joints": first[:1], "inverseBindMatrices": 0},
            {"joints": first[:2], "inverseBindMatrices": 0},
        ]
        self.assertEqual(loaded(document).bones, {"hips": place(0), "spine": place(1)})

    def test_the_first_scene_names_the_blender_release(self) -> None:
        for scenes, release in (
            (
                [{"extras": {"blender": "5.4.0 Alpha"}}, {"extras": {"blender": "4.5"}}],
                "5.4.0 Alpha",
            ),
            ([{}], None),
            ([], None),
        ):
            with self.subTest(scenes=scenes):
                self.assertEqual(loaded(model() | {"scenes": scenes}).blender, release)

    def test_data_that_is_no_glb_file_of_gltf_2_is_refused(self) -> None:
        valid = glb(model(), binary())
        for name, data in (
            ("empty", b""),
            ("cut", empty_json(19)),
            ("other magic", b"GLTF" + valid[4:]),
            ("version 1", glb(model(), binary(), version=1)),
        ):
            with self.subTest(name=name):
                self.assertEqual(self.refusal(data), "is not a GLB file of glTF 2.0")
        self.assertEqual(NOT_GLB, "is not a GLB file of glTF 2.0")

    def test_a_glb_file_without_a_skeleton_is_refused(self) -> None:
        document = model()
        del document["skins"]
        for name, data in (("header only", empty_json(20)), ("no skin", glb(document, b""))):
            with self.subTest(name=name):
                self.assertEqual(self.refusal(data), "holds no glTF 2.0 character with a skeleton")
        self.assertEqual(NO_CHARACTER, "holds no glTF 2.0 character with a skeleton")

    def test_a_file_that_points_at_what_it_lacks_is_refused(self) -> None:
        def mesh(document: Data) -> None:
            document["nodes"][-1]["mesh"] = 99

        def positions(document: Data) -> None:
            document["meshes"][0]["primitives"][0]["attributes"] = {"NORMAL": 1}

        def corners(document: Data) -> None:
            del document["accessors"][1]["min"]

        def matrices(document: Data) -> None:
            del document["accessors"][0]["bufferView"]

        breaks: tuple[Callable[[Data], None], ...] = (mesh, positions, corners, matrices)
        for break_it in breaks:
            with self.subTest(lacks=break_it.__name__):
                document = model()
                break_it(document)
                self.assertEqual(self.refusal(glb(document, binary())), NO_CHARACTER)

    def test_matrices_that_are_cut_or_cannot_be_inverted_are_refused(self) -> None:
        for name, data in (("cut", binary()[:-4]), ("zero", bytes(len(binary())))):
            with self.subTest(name=name):
                self.assertEqual(self.refusal(glb(model(), data)), NO_CHARACTER)


class ProblemsTest(unittest.TestCase):
    def test_an_object_follows_a_bone_through_its_skin_or_the_bone_that_carries_it(self) -> None:
        document = skeleton()
        add_mesh(document, "body", 1, LOW, HIGH, name="skinned")
        add_mesh(document, "glasses", 1, LOW, HIGH, name="frame", skin=None)
        add_mesh(document, "glasses", 1, LOW, HIGH, name="lens", skin=None)
        add_mesh(document, "table", 1, LOW, HIGH, name="table", skin=None)
        nodes = document["nodes"]
        nodes[list(BONES).index("head")].setdefault("children", []).append(len(nodes) - 3)
        nodes[-3]["children"] = [len(nodes) - 2]
        self.assertEqual(loaded(document).problems, ("object table follows no bone",))

    def test_an_object_without_a_group_is_named_and_not_counted(self) -> None:
        document = skeleton()
        add_mesh(document, None, 40, LOW, HIGH, name="lost")
        add_mesh(document, "body", 1, LOW, HIGH)
        found = loaded(document)
        self.assertEqual(found.problems, ("object lost names no group",))
        self.assertEqual(found.triangles, {"body": 1})

    def test_a_shading_is_clean_soft_or_flat(self) -> None:
        document = skeleton()
        for shading in ("clean", "soft", "flat", "shiny"):
            extras = {"group": "body", "shading": shading}
            add_mesh(document, "body", 1, LOW, HIGH, name=shading, extras=extras)
        self.assertEqual(
            loaded(document).problems,
            ("object shiny has the shading 'shiny', expected one of: clean, soft, flat",),
        )

    def test_every_problem_of_an_object_is_listed(self) -> None:
        document = skeleton()
        extras = {"shading": "x"}
        add_mesh(document, None, 1, LOW, HIGH, name="stray", skin=None, extras=extras)
        self.assertEqual(
            loaded(document).problems,
            (
                "object stray follows no bone",
                "object stray names no group",
                "object stray has the shading 'x', expected one of: clean, soft, flat",
            ),
        )

    def test_vertices_without_a_bone_are_reported_by_the_bone_blender_adds(self) -> None:
        document = model()
        document["nodes"][3]["name"] = "neutral_bone"
        self.assertEqual(
            loaded(document).problems,
            ("has vertices without a bone, for which Blender added neutral_bone",),
        )

    def test_files_outside_the_model_are_reported_after_the_objects(self) -> None:
        document = model()
        add_mesh(document, None, 1, LOW, HIGH, name="stray")
        document["buffers"] = [{}, {"uri": "body.bin"}, {"uri": "data:application/gltf-buffer,"}]
        document["images"] = [
            {"uri": "data:image/png;base64,"},
            {"uri": "https://example.org/face.png"},
            {},
        ]
        self.assertEqual(
            loaded(document).problems,
            (
                "object stray names no group",
                "loads body.bin from outside the file",
                "loads https://example.org/face.png from outside the file",
            ),
        )
