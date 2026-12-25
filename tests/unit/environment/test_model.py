import unittest

from animonio.character.figure.glb import GlbError
from animonio.environment.model import NO_MODEL, Model, read
from tests.unit.character.figure.glbs import BLENDER, glb
from tests.unit.environment.worlds import Data, model


class ReadTest(unittest.TestCase):
    def test_a_model_names_the_blender_that_built_it(self) -> None:
        self.assertEqual(read(glb(model(), b"")), Model(BLENDER, ()))

    def test_a_model_without_a_release_or_a_scene_names_none(self) -> None:
        nameless: list[Data] = [{"scenes": []}, {"scenes": [{}]}]
        for scenes in nameless:
            with self.subTest(scenes=scenes):
                self.assertEqual(read(glb(model() | scenes, b"")), Model(None, ()))

    def test_every_object_keeps_to_the_known_shadings(self) -> None:
        document = model(extras={"shading": "shiny"})
        document["nodes"].append({"name": "trunk", "mesh": 0, "extras": {"shading": "flat"}})
        problems = read(glb(document, b"")).problems
        self.assertEqual(len(problems), 1)
        self.assertIn("crown", problems[0])
        self.assertIn("shiny", problems[0])

    def test_files_outside_the_model_are_reported(self) -> None:
        document = model() | {"buffers": [{"uri": "a.bin"}], "images": [{"uri": "b.png"}]}
        problems = read(glb(document, b"")).problems
        self.assertEqual(len(problems), 2)
        self.assertIn("a.bin", problems[0])
        self.assertIn("b.png", problems[1])

    def test_a_file_without_a_model_is_refused(self) -> None:
        bare: Data = model() | {"nodes": [{"name": "empty"}]}
        for document in ({}, bare):
            with self.subTest(document=document), self.assertRaises(GlbError) as raised:
                read(glb(document, b""))
            self.assertEqual(str(raised.exception), NO_MODEL)
