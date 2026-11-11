import unittest
from pathlib import Path

from animonio.stages.render.hyperframes import HyperFrames
from animonio.stages.render.port import Renderer, RenderError


class PortTest(unittest.TestCase):
    def test_the_hyperframes_adapter_implements_the_renderer_port(self) -> None:
        renderer: Renderer = HyperFrames(2, Path("cache"))
        self.assertEqual(renderer, HyperFrames(2, Path("cache")))

    def test_render_errors_are_exceptions_that_may_carry_the_renderer_output(self) -> None:
        self.assertTrue(issubclass(RenderError, Exception))
        self.assertEqual(RenderError("no composition").output, "")
        self.assertEqual(RenderError("failed", "page crashed\n").output, "page crashed\n")
