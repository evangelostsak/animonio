import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from animonio.character.errors import CharacterError, file_problem
from animonio.character.figure.files import load_figure
from animonio.character.freeze import freeze
from animonio.character.layers import REQUIRED
from animonio.character.load import load
from animonio.spec.models import Project
from animonio.stages.lipsync.rhubarb import LipSyncError
from animonio.stages.lipsync.sync import Synced, extended_shapes, key, sync
from tests.unit.character.figure.glbs import write_figure
from tests.unit.character.samples.drawings import EVERY_LAYER, definition, write_character
from tests.unit.generation.puppet.puppets import rig
from tests.unit.stages.lipsync.fakes import FakeRhubarb, absent, answer

GOLDEN = "c5d8068f628ef5f6ef23cd499ce2c2fb5bac27b60048c461eb730833fb8848de"
CHARACTERS = {
    "max": ("recipe", (*REQUIRED, "mouth/g", "mouth/x")),
    "eve": ("generated", REQUIRED),
    "pip": ("puppet", (*REQUIRED, "mouth/h")),
    "ada": ("portrait", EVERY_LAYER),
}
LINES = (
    {"id": "l01", "speaker": "max", "text": "Hi, I am Max."},
    {"id": "l02", "voice": "narrator", "text": "Max waves."},
    {"id": "l03", "speaker": "eve", "text": "Hello."},
    {"id": "l04", "speaker": "ada", "text": "Good day."},
    {"id": "l05", "speaker": "pip", "text": "Bye."},
)
ANSWERS = {
    "l01.wav": answer((0.0, 0.25, "X"), (0.25, 0.5, "D"), (0.5, 0.75, "G")),
    "l03.wav": answer((0.0, 0.5, "A"), (0.5, 0.75, "C")),
    "l05.wav": answer((0.0, 0.25, "H"), (0.25, 0.5, "A")),
}


def project(lines: tuple[dict[str, str], ...] = LINES, **refs: str) -> Project:
    return Project.model_validate(
        {
            "format": {"width": 2, "height": 2, "fps": 30},
            "voices": {"narrator": {"engine": "speech", "model": "kokoro", "voice": "af_heart"}},
            "characters": {
                name: {"ref": refs.get(name, f"{name}@v1"), "voice": "narrator"}
                for name in CHARACTERS
            },
            "scenes": [{"id": "intro", "lines": list(lines)}],
        }
    )


def analysis(take: Path, shapes: str, dialog: str) -> dict[str, Any]:
    return {
        "arguments": [
            "--quiet",
            "--recognizer",
            "pocketSphinx",
            "--exportFormat",
            "json",
            "--dialogFile",
            mock.ANY,
            "--extendedShapes",
            shapes,
            str(take),
        ],
        "dialog": dialog,
    }


class SyncTest(unittest.TestCase):
    directory: Path
    store: Path
    work: Path
    fake: FakeRhubarb

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        self.store = self.directory / "characters"
        for name, (kind, layers) in CHARACTERS.items():
            directory = write_character(self.store, name, definition(kind=kind), layers)
            if kind == "puppet":
                rig(directory)
            freeze(load(self.store, name))
        self.work = self.directory / "work"
        (self.work / "takes").mkdir(parents=True)
        for line in LINES:
            self.take(line["id"]).write_bytes(f"take {line['id']}".encode())
        self.fake = FakeRhubarb(self.directory / "bin")
        self.fake.plan(answers=ANSWERS)

    def take(self, line: str) -> Path:
        return self.work / "takes" / f"{line}.wav"

    def cues(self) -> dict[str, Any]:
        return {
            path.stem: json.loads(path.read_text(encoding="utf-8"))
            for path in sorted((self.work / "cues").iterdir())
        }

    def sync(self, lines: tuple[dict[str, str], ...] = LINES, **refs: str) -> Synced:
        with self.fake:
            return sync(project(lines, **refs), self.store, self.work)

    def failure(self) -> str:
        with self.assertRaises(LipSyncError) as raised:
            self.sync()
        return str(raised.exception)

    def test_every_line_of_a_cutout_or_puppet_gets_mouth_cues_in_its_cue_file(self) -> None:
        self.assertEqual(self.sync(), Synced(self.work / "cues", 3, 0))
        self.assertEqual(
            (self.work / "cues" / "l01.json").read_text(encoding="utf-8"),
            json.dumps(
                {
                    "rhubarb": "1.14.0",
                    "cues": [
                        {"start": 0.0, "end": 0.25, "shape": "X"},
                        {"start": 0.25, "end": 0.5, "shape": "D"},
                        {"start": 0.5, "end": 0.75, "shape": "G"},
                    ],
                },
                indent=2,
            )
            + "\n",
        )
        self.assertEqual(
            {line: [cue["shape"] for cue in cues["cues"]] for line, cues in self.cues().items()},
            {"l01": ["X", "D", "G"], "l03": ["A", "C"], "l05": ["H", "A"]},
        )

    def test_the_script_text_and_the_character_extended_shapes_are_passed_to_rhubarb(
        self,
    ) -> None:
        self.sync()
        self.assertEqual(
            self.fake.calls,
            [
                {"arguments": ["--version"], "dialog": None},
                analysis(self.take("l01"), "GX", "Hi, I am Max."),
                analysis(self.take("l03"), "", "Hello."),
                analysis(self.take("l05"), "H", "Bye."),
            ],
        )

    def test_a_3d_character_is_lip_synced_with_every_extended_shape(self) -> None:
        freeze(load_figure(write_figure(self.store, "doll"), "doll"))
        self.assertEqual(self.sync((LINES[0],), max="doll@v1").analysed, 1)
        self.assertEqual(self.fake.calls[-1], analysis(self.take("l01"), "GHX", "Hi, I am Max."))

    def test_cached_cues_need_no_rhubarb_until_their_take_changes(self) -> None:
        self.sync()
        first = self.cues()
        with absent(self.directory / "empty"):
            again = sync(project(), self.store, self.work)
        self.assertEqual((again, self.cues()), (Synced(self.work / "cues", 0, 3), first))
        self.take("l03").write_bytes(b"another take")
        self.fake.plan(answers={"l03.wav": answer((0.0, 0.5, "B"))})
        self.assertEqual(self.sync(), Synced(self.work / "cues", 1, 2))
        self.assertEqual(
            self.fake.calls[4:],
            [
                {"arguments": ["--version"], "dialog": None},
                analysis(self.take("l03"), "", "Hello."),
            ],
        )
        self.assertEqual(self.cues()["l03"]["cues"], [{"start": 0.0, "end": 0.5, "shape": "B"}])

    def test_a_new_script_text_or_mouth_set_analyses_the_same_take_again(self) -> None:
        self.sync()
        reworded = {**LINES[0], "text": "Hi, I'm Max."}
        self.assertEqual(self.sync((reworded, *LINES[1:])), Synced(self.work / "cues", 1, 2))
        self.assertEqual(self.fake.calls[-1], analysis(self.take("l01"), "GX", "Hi, I'm Max."))
        layer = self.store / "max" / "layers" / "mouth" / "h.svg"
        layer.write_bytes((self.store / "max" / "layers" / "mouth" / "g.svg").read_bytes())
        freeze(load(self.store, "max"))
        self.assertEqual(self.sync(max="max@v2"), Synced(self.work / "cues", 1, 2))
        self.assertEqual(self.fake.calls[-1], analysis(self.take("l01"), "GHX", "Hi, I am Max."))

    def test_a_line_without_a_cutout_or_puppet_has_no_cue_file(self) -> None:
        self.sync()
        narrated = {"id": "l01", "voice": "narrator", "text": "Hi, I am Max."}
        self.assertEqual(self.sync((narrated, *LINES[1:])), Synced(self.work / "cues", 0, 2))
        self.assertEqual(sorted(self.cues()), ["l03", "l05"])

    def test_a_project_without_a_speaking_cutout_or_puppet_needs_no_rhubarb(self) -> None:
        with absent(self.directory / "empty"):
            synced = sync(project((LINES[1], LINES[3])), self.store, self.work)
        self.assertEqual((synced, self.cues()), (Synced(self.work / "cues", 0, 0), {}))

    def test_another_rhubarb_release_stops_the_run_before_any_analysis(self) -> None:
        self.fake.plan(version="Rhubarb Lip Sync version 1.13.0", answers=ANSWERS)
        self.assertEqual(
            self.failure(),
            "rhubarb --version reports 'Rhubarb Lip Sync version 1.13.0', "
            "but animonio needs Rhubarb Lip Sync version 1.14.0",
        )
        self.assertEqual(len(self.fake.calls), 1)

    def test_a_missing_take_names_the_command_to_run(self) -> None:
        self.take("l03").unlink()
        self.assertEqual(
            self.failure(),
            f"line l03: no take at {self.take('l03')}; run animonio speak first",
        )
        self.assertEqual(self.fake.calls, [])

    def test_a_failed_analysis_names_the_line_and_is_not_cached(self) -> None:
        self.fake.plan(status=1, stderr="[Fatal] Error processing file.\n")
        self.assertEqual(
            self.failure(), "line l01: rhubarb exited with status 1: [Fatal] Error processing file."
        )
        self.fake.plan(default='{"metadata": {}}')
        self.assertEqual(self.failure(), "line l01: rhubarb answered without mouth cues")
        cached = [path.suffix for path in (self.work / "cache" / "cues").iterdir()]
        self.assertEqual(cached, [".txt"])

    def test_the_first_character_version_that_fails_verification_stops_the_run(self) -> None:
        with self.assertRaises(CharacterError) as raised, self.fake:
            sync(project(ada="ada@v2", max="max@v2"), self.store, self.work)
        self.assertEqual(
            raised.exception.problems,
            [file_problem(self.store / "ada" / "v2", "is missing, so ada@v2 is not frozen")],
        )


class ExtendedShapesTest(unittest.TestCase):
    def test_only_the_extended_mouths_a_character_has_are_named(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = Path(directory)
            for name, layers, shapes in (
                ("every", EVERY_LAYER, "GHX"),
                ("rest", (*REQUIRED, "mouth/x"), "X"),
                ("basic", REQUIRED, ""),
            ):
                with self.subTest(name=name):
                    write_character(store, name, definition(), layers)
                    self.assertEqual(extended_shapes(load(store, name)), shapes)

    def test_a_3d_character_has_every_extended_mouth(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            figure = load_figure(write_figure(Path(directory), "doll"), "doll")
            self.assertEqual(extended_shapes(figure), "GHX")


class KeyTest(unittest.TestCase):
    def test_the_key_stays_the_sha_256_digest_of_the_cue_identity(self) -> None:
        self.assertEqual(key(b"take", "Hi.", "GX"), GOLDEN)

    def test_take_dialog_and_extended_shapes_each_change_the_key(self) -> None:
        base = key(b"take", "Hi.", "GX")
        for take, dialog, shapes in (
            (b"other", "Hi.", "GX"),
            (b"take", "Hey.", "GX"),
            (b"take", "Hi.", "X"),
        ):
            with self.subTest(take=take, dialog=dialog, shapes=shapes):
                self.assertNotEqual(key(take, dialog, shapes), base)
