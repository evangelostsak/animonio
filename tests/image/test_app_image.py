import hashlib
import re
import unittest
from importlib.metadata import version

from animonio import __version__
from animonio.stages.compose.glyphs import FONT
from animonio.stages.lipsync.rhubarb import NAME, VERSION
from animonio.stages.render.hyperframes import VERSION as HYPERFRAMES
from tests.image.containers import image, run
from tests.repository import ROOT

DOCKERFILE = (ROOT / "Dockerfile").read_text(encoding="utf-8")
WORKFLOWS = "/usr/share/animonio/workflows"


class AppImageTest(unittest.TestCase):
    image_name: str

    @classmethod
    def setUpClass(cls) -> None:
        cls.image_name = image("ANIMONIO_APP_IMAGE")

    def test_entry_point_is_the_animonio_cli(self) -> None:
        result = run(self.image_name, "animonio", "--version")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, f"animonio {__version__}\n")

    def test_python_is_the_pinned_release(self) -> None:
        result = run(self.image_name, "python", "--version")
        self.assertEqual(result.stdout, "Python 3.12.15\n")

    def test_ffmpeg_runs(self) -> None:
        result = run(self.image_name, "ffmpeg", "-hide_banner", "-version")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.startswith("ffmpeg version "))

    def test_rhubarb_is_the_release_lip_sync_needs(self) -> None:
        result = run(self.image_name, "rhubarb", "--version")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), f"{NAME} version {VERSION}")

    def test_node_is_the_pinned_release(self) -> None:
        result = run(self.image_name, "node", "--version")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(DOCKERFILE, rf"(?m)^FROM node:{re.escape(result.stdout[1:-1])}-")

    def test_hyperframes_is_the_release_the_renderer_needs(self) -> None:
        result = run(self.image_name, "hyperframes", "--version")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), HYPERFRAMES)

    def test_gsap_whose_license_is_not_free_is_not_shipped(self) -> None:
        notice = "gsap.com/standard-license"
        result = run(self.image_name, "grep", "-rlF", notice, "/opt/hyperframes")
        self.assertEqual((result.returncode, result.stdout), (1, ""), result.stderr)

    def test_hyperframes_renders_with_the_pinned_chrome_headless_shell(self) -> None:
        browser = run(self.image_name, "printenv", "HYPERFRAMES_BROWSER_PATH").stdout.strip()
        self.assertEqual(browser, "/opt/chrome/chrome-headless-shell")
        result = run(self.image_name, browser, "--version")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "Google Chrome for Testing 152.0.7977.30")

    def test_compositions_draw_text_with_the_bundled_font(self) -> None:
        digest = "import hashlib; print(hashlib.sha256(FONT.read_bytes()).hexdigest())"
        result = run(
            self.image_name,
            "python",
            "-c",
            f"from animonio.stages.compose.glyphs import FONT; {digest}",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), hashlib.sha256(FONT.read_bytes()).hexdigest())

    def test_the_pinned_pillow_writes_and_reads_the_layers_of_generated_characters(self) -> None:
        script = (
            "import PIL; from animonio.generation import cutout; "
            "layer = cutout.encode(cutout.blank((16, 8))); "
            "print(PIL.__version__, cutout.decode(layer).size)"
        )
        result = run(self.image_name, "python", "-c", script)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, f"{version('pillow')} (16, 8)\n")

    def test_every_workflow_ships_with_its_folder(self) -> None:
        result = run(self.image_name, "find", WORKFLOWS, "-name", "*.yml")
        self.assertEqual(result.returncode, 0, result.stderr)
        shipped = sorted(line.removeprefix(f"{WORKFLOWS}/") for line in result.stdout.split())
        committed = sorted(
            path.relative_to(ROOT / "workflows").as_posix()
            for path in (ROOT / "workflows").rglob("*.yml")
        )
        self.assertEqual(shipped, committed)
        self.assertIn("references-to-image/3.yml", shipped)

    def test_runs_as_the_unprivileged_animonio_user(self) -> None:
        result = run(self.image_name, "id")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.startswith("uid=10001(animonio) gid=10001(animonio) "))

    def test_telemetry_and_self_updates_are_disabled(self) -> None:
        for variable in (
            "HYPERFRAMES_NO_TELEMETRY",
            "DO_NOT_TRACK",
            "HYPERFRAMES_NO_UPDATE_CHECK",
            "HYPERFRAMES_NO_AUTO_INSTALL",
        ):
            with self.subTest(variable=variable):
                self.assertEqual(run(self.image_name, "printenv", variable).stdout, "1\n")

    def test_development_tools_are_not_shipped(self) -> None:
        for tool in ("ruff", "pytest", "mypy", "ansible"):
            with self.subTest(tool=tool):
                self.assertNotEqual(run(self.image_name, tool, "--version").returncode, 0)
