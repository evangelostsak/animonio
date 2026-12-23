import unittest

from animonio.stages.compose.build import COMPOSITION, compose
from tests.image.containers import image, mounted
from tests.image.stages.media import TOOLS
from tests.unit.stages.compose.studio import Studio, document


class ComposeTest(unittest.TestCase):
    def test_the_app_image_writes_the_same_composition_as_the_sources(self) -> None:
        with Studio() as inside, Studio() as outside:
            project = inside.project(document())
            result = mounted(
                image("ANIMONIO_APP_IMAGE"),
                inside.source.parent,
                "compose",
                "--characters",
                str(inside.characters),
                "--work",
                str(inside.work),
                str(inside.source / "project.yml"),
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            directory = inside.work / COMPOSITION
            self.assertEqual(result.stdout, f"{directory}: 80 frames at 10 fps\n")
            compose(project, outside.source, outside.characters, outside.work, TOOLS)
            for name in ("index.html", "player.js", "fonts/noto-sans-regular.ttf"):
                with self.subTest(name=name):
                    self.assertEqual(
                        (directory / name).read_bytes(),
                        (outside.work / COMPOSITION / name).read_bytes(),
                    )
