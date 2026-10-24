import hashlib
import re
import tomllib
import unittest

import yaml

from animonio.maintenance.images.pins import find, sources
from animonio.maintenance.images.pulls import NOTES
from tests.repository import RELEASES, ROOT, VENDORED, relative, repository_files

REQUIREMENT_REFERENCE = re.compile(
    r"requirements/(?:\d{3}-|README)|\breq(?:uirement)?\s+\[?\d{3}\b|\[\d{3}\]", re.IGNORECASE
)
TEXT_SUFFIXES = {".py", ".toml", ".yml", ".yaml", ".sh", ".cfg", ".json", ".j2", ".txt", ".md"}
EXACT_PIN = re.compile(r"^[A-Za-z0-9_.-]+==[A-Za-z0-9_.+-]+$")
BASE = re.compile(r"(?:^FROM (?:--\S+ )*|^COPY .*--from=)(\S+)", re.MULTILINE)
STAGE = re.compile(r"^FROM .* AS (\S+)$", re.MULTILINE)
MAKE_IMAGE = re.compile(r"^\w*IMAGE :?= (\S+)$", re.MULTILINE)
COMPOSE_IMAGE = re.compile(r"^ +image: (\S+)", re.MULTILINE)
CONTAINER_SUITES = tuple(
    f"tests/{suite}/" for suite in ("deploy", "e2e", "external", "image", "performance", "speech")
)
QUOTED_IMAGE = re.compile(r"\"([a-z][a-z0-9._/-]*:(?:\d+\.|latest|[\w.-]+@)[\w.:@-]*)\"")
IMAGE_RULE = re.compile(r"# Exception: image (?:stays|may) ")
COMPOSE = ROOT / "src" / "animonio" / "stages" / "compose"
SCRIPT = {
    "Date": re.compile(r"\bDate\b"),
    "Math.random": re.compile(r"\bMath\s*\.\s*random\b"),
    "setTimeout": re.compile(r"\bsetTimeout\b"),
    "setInterval": re.compile(r"\bsetInterval\b"),
    "requestAnimationFrame": re.compile(r"\brequestAnimationFrame\b"),
}
STYLE = {
    "a CSS transition": re.compile(r"(?<![\w-])transition(?:-[a-z-]+)?\s*:"),
    "a CSS animation": re.compile(r"(?<![\w-])animation(?:-[a-z-]+)?\s*:|@keyframes\b"),
}
COMPOSITION_RULES = {".js": SCRIPT, ".css": STYLE, ".html": SCRIPT | STYLE}


def impurities(text: str, suffix: str) -> list[str]:
    return [name for name, pattern in COMPOSITION_RULES[suffix].items() if pattern.search(text)]


class SourceHygieneTest(unittest.TestCase):
    def test_no_file_names_a_requirement(self) -> None:
        candidates = [
            path
            for path in repository_files()
            if path.suffix in TEXT_SUFFIXES or path.name in {"Makefile", "Dockerfile"}
        ]
        offenders = [
            relative(path)
            for path in candidates
            if REQUIREMENT_REFERENCE.search(path.read_text(encoding="utf-8"))
        ]
        self.assertEqual(offenders, [])

    def test_development_dependencies_are_pinned_exactly(self) -> None:
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        loose = [spec for spec in project["dependency-groups"]["dev"] if not EXACT_PIN.match(spec)]
        self.assertEqual(loose, [])


def named_images() -> set[str]:
    """Returns every image that the repository names, read without the updater's own pattern."""
    found: set[str] = set()
    for path in repository_files():
        text = path.read_text(encoding="utf-8") if path.suffix in {"", ".yml", ".j2", ".py"} else ""
        if path.name.endswith("Dockerfile"):
            stages = set(STAGE.findall(text))
            found |= {name for name in BASE.findall(text) if name not in stages}
        elif path.name == "Makefile":
            found |= set(MAKE_IMAGE.findall(text))
        elif path.match("roles/*/vars/*.yml") or path.match("roles/*/defaults/*.yml"):
            variables = yaml.safe_load(text)
            found |= {value for name, value in variables.items() if name.endswith("_image")}
        elif "compose" in path.name and path.suffix in {".yml", ".j2"}:
            found |= set(COMPOSE_IMAGE.findall(text))
        elif relative(path).startswith(CONTAINER_SUITES):
            found |= set(QUOTED_IMAGE.findall(text))
    return {name for name in found if "$" not in name and "{{" not in name}


class ImagePinTest(unittest.TestCase):
    def test_the_updater_finds_every_image_and_each_is_pinned_by_digest(self) -> None:
        self.assertEqual({str(pin.image) for pin in find(ROOT)}, named_images())

    def test_one_tag_has_the_same_digest_everywhere(self) -> None:
        images = {pin.image for pin in find(ROOT)}
        self.assertEqual(len({(image.name, image.tag) for image in images}), len(images))

    def test_the_release_notes_of_exactly_the_pinned_images_are_known(self) -> None:
        self.assertEqual({pin.image.name for pin in find(ROOT)}, set(NOTES))

    def test_every_rule_for_an_image_is_understood(self) -> None:
        written = [
            relative(path)
            for path in sources(ROOT)
            if not relative(path).startswith("tests/unit/")
            for _ in IMAGE_RULE.finditer(path.read_text(encoding="utf-8"))
        ]
        understood = [relative(pin.path) for pin in find(ROOT) if pin.rule is not None]
        self.assertEqual(understood, written)


class ImpuritiesTest(unittest.TestCase):
    def test_every_clock_random_timer_transition_and_animation_is_found(self) -> None:
        cases = [
            ("const now = Date.now();", ".js", ["Date"]),
            ("new Date(0)", ".html", ["Date"]),
            ("Math.random()", ".js", ["Math.random"]),
            ("Math . random()", ".js", ["Math.random"]),
            ("setTimeout(draw, 10)", ".js", ["setTimeout"]),
            ("setInterval(draw, 10)", ".js", ["setInterval"]),
            ("requestAnimationFrame(draw)", ".html", ["requestAnimationFrame"]),
            ("a { transition: opacity 1s; }", ".css", ["a CSS transition"]),
            ('<p style="transition-duration:1s">', ".html", ["a CSS transition"]),
            ("a { animation: spin 1s; }", ".css", ["a CSS animation"]),
            ("a { animation-name : spin; }", ".css", ["a CSS animation"]),
            ("@keyframes spin {}", ".html", ["a CSS animation"]),
        ]
        for text, suffix, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(impurities(text, suffix), expected)

    def test_look_alikes_are_not_found(self) -> None:
        cases = [
            ("const updated = lastDate + Datetime;", ".js"),
            ("random(); Math.round(x);", ".js"),
            ("a { --transition: 1s; transform: scale(1); }", ".css"),
            ('<div data-start="0" data-animation="none">', ".html"),
        ]
        for text, suffix in cases:
            with self.subTest(text=text):
                self.assertEqual(impurities(text, suffix), [])

    def test_scripts_are_not_checked_for_styles_or_styles_for_scripts(self) -> None:
        self.assertEqual(impurities("Date", ".css"), [])
        self.assertEqual(impurities("a { transition: none; }", ".js"), [])


class CompositionSourcesTest(unittest.TestCase):
    def test_vendored_files_are_the_pinned_releases(self) -> None:
        for path, digest in VENDORED.items():
            with self.subTest(path=relative(path)):
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
        for path, release in RELEASES.items():
            with self.subTest(release=release):
                self.assertIn(release, path.read_text(encoding="utf-8"))

    def test_every_script_of_a_library_is_pinned(self) -> None:
        libraries = {path.parent for path in VENDORED}
        scripts = {path for folder in libraries for path in folder.glob("*.js")}
        self.assertEqual(scripts, set(VENDORED))

    def test_composition_sources_are_pure_functions_of_time(self) -> None:
        # Exception: PixiJS and Three.js use timers inside, but compositions never start them and
        # HyperFrames freezes the clock while it renders, so both are pinned, not scanned.
        sources = sorted(
            path
            for path in COMPOSE.rglob("*")
            if path.suffix in COMPOSITION_RULES and path not in VENDORED
        )
        self.assertEqual(
            [relative(path) for path in sources],
            [
                "src/animonio/stages/compose/static/composition.css",
                "src/animonio/stages/compose/static/figure.js",
                "src/animonio/stages/compose/static/index.html",
                "src/animonio/stages/compose/static/paint.js",
                "src/animonio/stages/compose/static/player.js",
                "src/animonio/stages/compose/static/world.js",
            ],
        )
        found = [
            f"{relative(path)}: uses {name}"
            for path in sources
            for name in impurities(path.read_text(encoding="utf-8"), path.suffix)
        ]
        self.assertEqual(found, [])
