import os
import tempfile
import unittest
from pathlib import Path
from typing import Any

from animonio.spec.checks import (
    asset_problem,
    assets,
    check,
    duplicates,
    first_use,
    recordings,
    references,
)
from animonio.spec.models import Project
from animonio.spec.problems import Problem
from tests.unit.pipeline.documents import LINE, minimal, with_scene

NONE = "expected one of: (none declared)"


def project(document: dict[str, Any]) -> Project:
    return Project.model_validate(document)


def messages(problems: list[Problem]) -> list[str]:
    return [str(problem) for problem in problems]


class ReferencesTest(unittest.TestCase):
    def test_a_complete_project_has_no_unknown_references(self) -> None:
        document = with_scene(
            background="paper",
            elements=[
                {"type": "character", "character": "max", "from_line": "l01", "until_line": "l02"},
                {"type": "image", "asset": "paper", "from_line": "l02", "until_line": "l02"},
                {"type": "text", "text": "Hi", "from_line": "l01"},
            ],
            lines=[dict(LINE), {"id": "l02", "speaker": "max", "text": "Hello."}],
        )
        document.update(
            characters={"max": {"ref": "max@v1", "voice": "narrator"}},
            assets={"paper": "paper.svg", "bed": "bed.wav"},
            music={"asset": "bed"},
        )
        self.assertEqual(references(project(document)), [])

    def test_a_character_voice_must_be_declared(self) -> None:
        document = minimal()
        document["characters"] = {"max": {"ref": "max@v1", "voice": "host"}}
        self.assertEqual(
            messages(references(project(document))),
            ["characters.max.voice: unknown voice 'host', expected one of: narrator"],
        )

    def test_a_character_without_a_voice_speaks_no_line(self) -> None:
        document = with_scene(lines=[{"id": "l01", "speaker": "rex", "text": "Hi."}])
        document["characters"] = {"rex": {"ref": "companions/rex@v1"}}
        self.assertEqual(
            messages(references(project(document))),
            ["scenes[0].lines[0].speaker: character 'rex' has no voice"],
        )
        document["scenes"][0]["lines"] = [{"id": "l01", "voice": "narrator", "text": "Hi."}]
        self.assertEqual(references(project(document)), [])
        recorded = {"id": "l01", "speaker": "rex", "text": "Hi.", "recording": {"file": "a.wav"}}
        document["scenes"][0]["lines"] = [recorded]
        self.assertEqual(references(project(document)), [])

    def test_the_music_asset_must_be_declared(self) -> None:
        document = minimal()
        document["music"] = {"asset": "bed"}
        self.assertEqual(
            messages(references(project(document))),
            ["music.asset: unknown asset 'bed', expected one of: (none declared)"],
        )

    def test_a_scene_background_must_be_declared(self) -> None:
        self.assertEqual(
            messages(references(project(with_scene(background="paper")))),
            ["scenes[0].background: unknown asset 'paper', expected one of: (none declared)"],
        )

    def test_a_line_speaker_and_voice_must_be_declared(self) -> None:
        document = with_scene(
            lines=[
                {"id": "l01", "speaker": "max", "text": "Hi."},
                {"id": "l02", "voice": "host", "text": "Hi."},
            ]
        )
        self.assertEqual(
            messages(references(project(document))),
            [
                f"scenes[0].lines[0].speaker: unknown character 'max', {NONE}",
                "scenes[0].lines[1].voice: unknown voice 'host', expected one of: narrator",
            ],
        )

    def test_element_characters_and_assets_must_be_declared(self) -> None:
        document = with_scene(
            elements=[
                {"type": "character", "character": "max"},
                {"type": "image", "asset": "logo"},
                {"type": "text", "text": "logo"},
                {"type": "video", "asset": "forest"},
            ]
        )
        self.assertEqual(
            messages(references(project(document))),
            [
                f"scenes[0].elements[0].character: unknown character 'max', {NONE}",
                f"scenes[0].elements[1].asset: unknown asset 'logo', {NONE}",
                f"scenes[0].elements[3].asset: unknown asset 'forest', {NONE}",
            ],
        )

    def test_a_clip_behind_a_scene_must_be_declared(self) -> None:
        document = with_scene(
            background_video={"asset": "forest"},
            lines=[{"id": "l01", "speaker": "max", "text": "Hi."}],
        )
        self.assertEqual(
            messages(references(project(document))),
            [
                f"scenes[0].background_video.asset: unknown asset 'forest', {NONE}",
                f"scenes[0].lines[0].speaker: unknown character 'max', {NONE}",
            ],
        )
        document["assets"] = {"forest": "forest.mp4"}
        document["characters"] = {"max": {"ref": "max@v1", "voice": "narrator"}}
        self.assertEqual(references(project(document)), [])

    def test_element_lines_must_belong_to_the_scene(self) -> None:
        document = with_scene(
            elements=[{"type": "text", "text": "a", "from_line": "l02", "until_line": "l03"}]
        )
        document["scenes"].append({"id": "next", "lines": [{**LINE, "id": "l02"}]})
        self.assertEqual(
            messages(references(project(document))),
            [
                "scenes[0].elements[0].from_line: unknown line 'l02', expected one of: l01",
                "scenes[0].elements[0].until_line: unknown line 'l03', expected one of: l01",
            ],
        )

    def test_an_element_cannot_end_before_it_starts(self) -> None:
        document = with_scene(
            elements=[{"type": "text", "text": "a", "from_line": "l02", "until_line": "l01"}],
            lines=[dict(LINE), {**LINE, "id": "l02"}],
        )
        self.assertEqual(
            messages(references(project(document))),
            ["scenes[0].elements[0].until_line: 'l01' comes before 'l02'"],
        )

    def test_every_unknown_reference_is_reported_together(self) -> None:
        document = with_scene(
            background="paper", elements=[{"type": "character", "character": "x"}]
        )
        document.update(
            characters={
                "max": {"ref": "max@v1", "voice": "host"},
                "ann": {"ref": "ann@v1", "voice": "guest"},
            },
            music={"asset": "bed"},
        )
        self.assertEqual(
            messages(references(project(document))),
            [
                "characters.max.voice: unknown voice 'host', expected one of: narrator",
                "characters.ann.voice: unknown voice 'guest', expected one of: narrator",
                f"music.asset: unknown asset 'bed', {NONE}",
                f"scenes[0].background: unknown asset 'paper', {NONE}",
                "scenes[0].elements[0].character: unknown character 'x', expected one of: ann, max",
            ],
        )

    def test_an_element_may_start_without_an_end(self) -> None:
        document = with_scene(elements=[{"type": "text", "text": "a", "from_line": "l01"}])
        self.assertEqual(references(project(document)), [])

    def test_pose_switches_name_lines_of_the_scene(self) -> None:
        document = with_scene(
            background="paper",
            elements=[
                {"type": "character", "character": "max", "poses": {"l01": "wave", "l09": None}}
            ],
        )
        document["characters"] = {"max": {"ref": "max@v1", "voice": "narrator"}}
        self.assertEqual(
            messages(references(project(document))),
            [
                f"scenes[0].background: unknown asset 'paper', {NONE}",
                "scenes[0].elements[0].poses.l09: unknown line 'l09', expected one of: l01",
            ],
        )

    def test_turns_name_lines_of_the_scene(self) -> None:
        document = with_scene(
            background="paper",
            elements=[{"type": "character", "character": "max", "turns": {"l01": {}, "l07": {}}}],
        )
        document["characters"] = {"max": {"ref": "max@v1", "voice": "narrator"}}
        self.assertEqual(
            messages(references(project(document))),
            [
                f"scenes[0].background: unknown asset 'paper', {NONE}",
                "scenes[0].elements[0].turns.l07: unknown line 'l07', expected one of: l01",
            ],
        )

    def test_acts_are_checked_after_the_other_references_of_a_scene(self) -> None:
        document = with_scene(
            background="paper",
            elements=[
                {"type": "character", "character": "max", "acts": [{"line": "l09", "look": "sun"}]}
            ],
        )
        document["characters"] = {"max": {"ref": "max@v1", "voice": "narrator"}}
        self.assertEqual(
            messages(references(project(document))),
            [
                f"scenes[0].background: unknown asset 'paper', {NONE}",
                "scenes[0].elements[0].acts[0].line: unknown line 'l09', expected one of: l01",
                (
                    "scenes[0].elements[0].acts[0].look: unknown name 'sun', "
                    "expected one of: ahead, max, viewer"
                ),
            ],
        )

    def test_sounds_name_an_asset_and_a_line_of_their_scene(self) -> None:
        document = with_scene(
            background="paper",
            ambience={"asset": "wind"},
            footsteps={"asset": "step"},
            sounds=[
                {"asset": "bark", "line": "l01"},
                {"asset": "howl", "line": "l02"},
                {"asset": "bark"},
            ],
        )
        document["assets"] = {"bark": "bark.wav"}
        document["scenes"].append({"id": "next", "lines": [{**LINE, "id": "l02"}]})
        expected = "expected one of: bark"
        self.assertEqual(
            messages(references(project(document))),
            [
                f"scenes[0].background: unknown asset 'paper', {expected}",
                f"scenes[0].ambience.asset: unknown asset 'wind', {expected}",
                f"scenes[0].footsteps.asset: unknown asset 'step', {expected}",
                f"scenes[0].sounds[1].asset: unknown asset 'howl', {expected}",
                "scenes[0].sounds[1].line: unknown line 'l02', expected one of: l01",
            ],
        )

    def test_animations_name_the_motion_library(self) -> None:
        enters = "enter animation {}, expected one of: fade-in, pop-in, rise, slide-in-left, "
        enters += "slide-in-right"
        exits = "exit animation {}, expected one of: fade-out, pop-out, sink, slide-out-left, "
        exits += "slide-out-right"
        document = with_scene(
            elements=[
                {"type": "text", "text": "a", "enter": "rise", "exit": "sink"},
                {"type": "text", "text": "b", "enter": "fade-out", "exit": "fade-in"},
            ]
        )
        document["captions"] = {"enter": "zoom", "exit": "spin"}
        self.assertEqual(
            messages(references(project(document))),
            [
                "captions.enter: unknown " + enters.format("'zoom'"),
                "captions.exit: unknown " + exits.format("'spin'"),
                "scenes[0].elements[1].enter: unknown " + enters.format("'fade-out'"),
                "scenes[0].elements[1].exit: unknown " + exits.format("'fade-in'"),
            ],
        )


class DuplicatesTest(unittest.TestCase):
    def test_first_use_records_where_a_name_was_seen(self) -> None:
        seen: dict[str, str] = {}
        self.assertEqual(first_use(seen, "line", "l01", "scenes[0].lines[0].id"), [])
        self.assertEqual(seen, {"l01": "scenes[0].lines[0].id"})
        self.assertEqual(
            messages(first_use(seen, "line", "l01", "scenes[1].lines[0].id")),
            ["scenes[1].lines[0].id: line id 'l01' is already used at scenes[0].lines[0].id"],
        )

    def test_scene_ids_are_unique(self) -> None:
        document = minimal()
        document["scenes"].append({"id": "intro", "lines": [{**LINE, "id": "l02"}]})
        self.assertEqual(
            messages(duplicates(project(document))),
            ["scenes[1].id: scene id 'intro' is already used at scenes[0].id"],
        )

    def test_line_ids_are_unique_across_the_project(self) -> None:
        document = with_scene(lines=[dict(LINE), {**LINE, "id": "l02"}])
        document["scenes"].append({"id": "next", "lines": [{**LINE, "id": "l02"}]})
        document["scenes"].append({"id": "last", "lines": [{**LINE, "id": "l03"}]})
        self.assertEqual(
            messages(duplicates(project(document))),
            ["scenes[1].lines[0].id: line id 'l02' is already used at scenes[0].lines[1].id"],
        )

    def test_unique_ids_pass(self) -> None:
        self.assertEqual(duplicates(project(minimal())), [])


class AssetProblemTest(unittest.TestCase):
    root: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name).resolve()
        (self.root / "project").mkdir()
        (self.root / "project" / "assets").mkdir()
        (self.root / "project" / "assets" / "paper.svg").write_text("<svg/>", encoding="utf-8")
        (self.root / "secret.txt").write_text("secret", encoding="utf-8")

    def problem(self, relative: str) -> str | None:
        return asset_problem(self.root / "project", relative)

    def test_a_file_inside_the_project_directory_is_fine(self) -> None:
        self.assertIsNone(self.problem("assets/paper.svg"))
        self.assertIsNone(self.problem("assets/../assets/paper.svg"))

    def test_an_absolute_path_is_rejected(self) -> None:
        path = str(self.root / "project" / "assets" / "paper.svg")
        self.assertEqual(self.problem(path), f"{path!r} must be relative to the project file")

    def test_a_path_that_leaves_the_project_directory_is_rejected(self) -> None:
        self.assertEqual(
            self.problem("../secret.txt"), "'../secret.txt' leaves the project directory"
        )

    def test_a_symlink_that_leaves_the_project_directory_is_rejected(self) -> None:
        (self.root / "project" / "assets" / "link.txt").symlink_to(self.root / "secret.txt")
        self.assertEqual(
            self.problem("assets/link.txt"), "'assets/link.txt' leaves the project directory"
        )

    def test_a_symlink_inside_the_project_directory_is_fine(self) -> None:
        (self.root / "project" / "background.svg").symlink_to("assets/paper.svg")
        self.assertIsNone(self.problem("background.svg"))

    def test_a_missing_file_or_a_directory_is_rejected(self) -> None:
        self.assertEqual(self.problem("assets/none.svg"), "'assets/none.svg' is not a file")
        self.assertEqual(self.problem("assets"), "'assets' is not a file")

    def test_a_symlink_loop_is_rejected(self) -> None:
        (self.root / "project" / "a").symlink_to("b")
        (self.root / "project" / "b").symlink_to("a")
        self.assertEqual(self.problem("a"), "'a' cannot be resolved")


class AssetsTest(unittest.TestCase):
    def test_every_asset_resolves_against_the_project_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "paper.svg").write_text("<svg/>", encoding="utf-8")
            document = minimal()
            document["assets"] = {"paper": "paper.svg", "logo": "logo.png", "up": "../x"}
            self.assertEqual(
                messages(assets(project(document), Path(directory))),
                [
                    "assets.logo: 'logo.png' is not a file",
                    "assets.up: '../x' leaves the project directory",
                ],
            )

    def test_the_project_directory_may_be_relative(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "paper.svg").write_text("<svg/>", encoding="utf-8")
            document = minimal()
            document["assets"] = {"paper": "paper.svg"}
            relative = Path(os.path.relpath(directory))
            self.assertFalse(relative.is_absolute())
            self.assertEqual(assets(project(document), relative), [])


class RecordingsTest(unittest.TestCase):
    def test_a_recording_exists_and_names_a_person_who_is_declared(self) -> None:
        document = minimal()
        document["people"] = {"ann": {"name": "Ann Miller", "agreed_to": "My videos."}}
        files = (
            ("l02", {"file": "l02.wav", "by": "ann"}),
            ("l03", {"file": "l02.wav"}),
            ("l04", {"file": "l04.wav", "by": "bob"}),
            ("l05", {"file": "../l05.wav", "by": "ann"}),
        )
        document["scenes"].append(
            {
                "id": "outro",
                "lines": [{"id": name, "text": "Hi.", "recording": one} for name, one in files],
            }
        )
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "l02.wav").write_bytes(b"RIFF")
            found = messages(recordings(project(document), Path(directory)))
        at = "scenes[1].lines"
        self.assertEqual(
            found,
            [
                f"{at}[1].recording.by: line l03: nobody is named who speaks in the recording",
                f"{at}[2].recording.by: line l04: unknown person 'bob', expected one of: ann",
                f"{at}[2].recording.file: line l04: 'l04.wav' is not a file",
                f"{at}[3].recording.file: line l05: '../l05.wav' leaves the project directory",
            ],
        )


class CheckTest(unittest.TestCase):
    def test_check_reports_references_then_duplicates_then_assets_then_recordings(self) -> None:
        document = with_scene(background="paper")
        document["people"] = {"ann": {"name": "Ann Miller", "agreed_to": "My videos."}}
        recorded = {**LINE, "recording": {"file": "a.wav", "by": "ann"}}
        document["scenes"].append({"id": "intro", "lines": [recorded]})
        document["assets"] = {"logo": "logo.png"}
        with tempfile.TemporaryDirectory() as directory:
            found = messages(check(project(document), Path(directory)))
        self.assertEqual(
            found,
            [
                "scenes[0].background: unknown asset 'paper', expected one of: logo",
                "scenes[1].id: scene id 'intro' is already used at scenes[0].id",
                "scenes[1].lines[0].id: line id 'l01' is already used at scenes[0].lines[0].id",
                "assets.logo: 'logo.png' is not a file",
                "scenes[1].lines[0].recording.file: line l01: 'a.wav' is not a file",
            ],
        )
