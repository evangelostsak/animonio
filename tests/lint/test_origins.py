import hashlib
import re
import unittest
from fnmatch import fnmatchcase

import yaml

from tests.repository import ROOT, relative, repository_files

SOURCES = (ROOT / "assets" / "SOURCE.md").read_text(encoding="utf-8")
THIRD_PARTY = (ROOT / "THIRD_PARTY.md").read_text(encoding="utf-8")
TOOLS = (ROOT / "docs" / "architecture" / "tools.md").read_text(encoding="utf-8")
MODELS = ROOT / "roles" / "animonio" / "vars" / "models.yml"
MEDIA = {
    *(".avif", ".bmp", ".gif", ".ico", ".jpeg", ".jpg", ".png", ".psd", ".svg", ".tiff", ".webp"),
    *(".aac", ".flac", ".m4a", ".mid", ".mp3", ".ogg", ".opus", ".wav"),
    *(".mkv", ".mov", ".mp4", ".webm"),
    *(".blend", ".fbx", ".glb", ".gltf", ".inp", ".obj", ".vrm"),
    *(".otf", ".ttf", ".woff", ".woff2"),
}
RECORD = re.compile(r"^\| `(?P<files>[^`]+)` \|", re.MULTILINE)
ROW = re.compile(r"^\| (?!-)(?P<cells>.+) \|$", re.MULTILINE)
LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
REMARK = re.compile(r"\([^)]*\)|;.*")
FREE = re.compile(
    r"(?:MIT|MIT-CMU|ISC|Apache-2\.0|BSD|BSD-[23]-Clause|MPL-2\.0|(?:A|L)?GPL-\d\.\d\+?|GPL builds"
    r"|CC0-1\.0|CC-BY-4\.0|SIL Open Font License 1\.1)"
)
TEXTS = {
    "LICENSE": "0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0",
    "assets/licenses/cc0-1.0.txt": (
        "a2010f343487d3f7618affe54f789f5487602331c0a8d03f49e9a7c547cf0499"
    ),
    "assets/licenses/gpl-3.0.txt": (
        "3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986"
    ),
}
OWN = "AGPL-3.0-only"
NAMED = {
    "pyproject.toml": r'(?m)^license = "(.+)"$',
    "package.json": r'"license": "(.+)"',
    "package-lock.json": r'\A(?:.*\n){1,8}? +"license": "(.+)"',
    "Dockerfile": r'(?m)^LABEL org\.opencontainers\.image\.licenses="(.+)"$',
    "roles/animonio/meta/main.yml": r"(?m)^  license: (.+)$",
    "roles/docker/meta/main.yml": r"(?m)^  license: (.+)$",
    "roles/nvidia/meta/main.yml": r"(?m)^  license: (.+)$",
    "README.md": r"`(AGPL-[^`]+)`",
    "docs/license.md": r"`(AGPL-[^`]+)`",
    "docs/contributing/conventions.md": r"`(AGPL-[^`]+)`",
    "docs/architecture/decisions.md": r"`(AGPL-[^`]+)`",
    "docs/architecture/overview.md": r"`(AGPL-[^`]+)`",
    "docs/architecture/tools.md": r"`(AGPL-[^`]+)`",
}
BLENDER = re.compile(r"^\s*(?:import|from) bpy\b", re.MULTILINE)
BLENDER_HEADER = "# SPDX-License-Identifier: GPL-3.0-or-later\n"
GIVEN = re.compile(r"(?:characters/(?:companions/)?|environments/)[^/]+/(?=[^/]+\.yml$)|examples/")


def rows(text: str) -> list[list[str]]:
    return [match["cells"].split(" | ") for match in ROW.finditer(text)]


def unfree(license_text: str) -> list[str]:
    plain = REMARK.sub("", LINK.sub(r"\1", license_text))
    parts = [part.strip() for part in re.split(r" / |, | or ", plain)]
    return [part for part in parts if not FREE.fullmatch(part)]


def shipped_tools() -> dict[str, tuple[str, str]]:
    tools = {}
    for table in re.split(r"\n\n", TOOLS):
        head, *body = rows(table) or [[]]
        if "Verdict" not in head or "Project" not in head:
            continue
        place = {name.split(" (")[0]: number for number, name in enumerate(head)}
        for cells in body:
            if cells[place["Verdict"]] == "Adopt":
                tools[cells[place["Project"]]] = (cells[place["License"]], cells[place["Class"]])
    return tools


class AssetTest(unittest.TestCase):
    def test_every_sound_picture_font_and_model_has_a_recorded_origin(self) -> None:
        recorded = [match["files"] for match in RECORD.finditer(SOURCES + THIRD_PARTY)]
        unrecorded = [
            relative(path)
            for path in repository_files()
            if path.suffix.lower() in MEDIA
            and not any(fnmatchcase(relative(path), files) for files in recorded)
        ]
        self.assertEqual(unrecorded, [])

    def test_every_recorded_asset_exists(self) -> None:
        names = [relative(path) for path in repository_files()]
        missing = [
            match["files"]
            for match in RECORD.finditer(SOURCES)
            if not any(fnmatchcase(name, match["files"]) for name in names)
        ]
        self.assertEqual(missing, [])


class OwnLicenseTest(unittest.TestCase):
    def test_every_license_text_is_the_unchanged_official_one(self) -> None:
        for name, digest in TEXTS.items():
            with self.subTest(file=name):
                self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest)

    def test_every_place_names_the_same_license(self) -> None:
        roles = {relative(path) for path in (ROOT / "roles").glob("*/meta/main.yml")}
        self.assertLessEqual(roles, NAMED.keys())
        for name, pattern in NAMED.items():
            with self.subTest(file=name):
                named = set(re.findall(pattern, (ROOT / name).read_text(encoding="utf-8")))
                self.assertEqual(named, {OWN})

    def test_every_script_that_uses_blender_is_under_the_gpl(self) -> None:
        scripts = {
            relative(path): text
            for path in repository_files()
            if path.suffix == ".py" and BLENDER.search(text := path.read_text(encoding="utf-8"))
        }
        self.assertIn("characters/dummy/model/build.py", scripts)
        bare = [name for name, text in scripts.items() if not text.startswith(BLENDER_HEADER)]
        self.assertEqual(bare, [])

    def test_a_file_next_to_everything_that_is_there_to_be_copied_says_so(self) -> None:
        found = (GIVEN.match(relative(path)) for path in repository_files())
        folders = {match[0] for match in found if match}
        self.assertLessEqual({"characters/dummy/", "environments/forest/", "examples/"}, folders)
        for folder in folders:
            with self.subTest(folder=folder):
                page = (ROOT / folder / "README.md").read_text(encoding="utf-8")
                self.assertIn("`CC0-1.0`", page)


class LicenseTest(unittest.TestCase):
    def test_a_license_that_forbids_selling_or_passing_on_is_found(self) -> None:
        for text, found in (
            ("[MIT](https://example.org/nc) but for its name; see there", ["MIT but for its name"]),
            ("MIT / CC-BY-NC", ["CC-BY-NC"]),
            ("Apache-2.0 / FLUX Non-Commercial License", ["FLUX Non-Commercial License"]),
            ("Proprietary", ["Proprietary"]),
            ("", [""]),
            ("Apache-2.0 or MIT, MIT", []),
            ("GPL-3.0 (most source files GPL-2.0+)", []),
            ("[SIL Open Font License 1.1](https://openfontlicense.org)", []),
        ):
            with self.subTest(license=text):
                self.assertEqual(unfree(text), found)

    def test_every_third_party_file_may_be_sold_and_passed_on(self) -> None:
        head, *files = rows(THIRD_PARTY.split("\n## ")[0])
        self.assertEqual(head[-1], "License")
        self.assertTrue(files)
        for cells in files:
            with self.subTest(file=cells[0]):
                self.assertEqual(unfree(cells[-1]), [])

    def test_every_adopted_tool_may_be_sold_and_passed_on(self) -> None:
        tools = shipped_tools()
        self.assertGreater(len(tools), 30)
        for project, (license_text, kind) in tools.items():
            with self.subTest(project=project):
                self.assertIn(kind, ("P", "C"))
                self.assertEqual(unfree(license_text), [])

    def test_every_model_of_a_workflow_may_be_sold_and_passed_on(self) -> None:
        models = yaml.safe_load(MODELS.read_text(encoding="utf-8"))["animonio_comfyui_manifest"]
        files = [file for model in models.values() for file in model["files"]]
        self.assertTrue(files)
        for file in files:
            with self.subTest(file=file["name"]):
                self.assertEqual(unfree(file["license"]), [])
