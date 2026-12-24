import json
import shutil
import tempfile
import unittest
from pathlib import Path

from animonio.character.freeze import freeze
from animonio.character.layers import REQUIRED
from animonio.character.load import load
from animonio.stages.lipsync.rhubarb import VERSION
from tests.image.containers import image, mounted
from tests.unit.character.samples.drawings import definition, write_character

REFERENCE = Path(__file__).with_name("reference-take.wav")
SILENT_UNTIL = 0.9
SPEECH = (1.05, 3.9)
OPEN_SHAPES = {"C", "D"}
PROJECT = """\
format: {width: 2, height: 2, fps: 30}
voices:
  max-voice: {engine: speech, model: kokoro, voice: am_michael}
characters:
  max: {ref: max@v1, voice: max-voice}
scenes:
  - id: intro
    lines:
      - {id: l01, speaker: max, text: "Hi there, I am Max, and I love a good story."}
"""


class LipsyncTest(unittest.TestCase):
    def test_the_reference_take_is_closed_in_its_silence_and_open_in_its_speech(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            characters, work = root / "characters", root / "work"
            write_character(characters, "max", definition(), (*REQUIRED, "mouth/x"))
            freeze(load(characters, "max"))
            (root / "project.yml").write_text(PROJECT, encoding="utf-8")
            (work / "takes").mkdir(parents=True)
            shutil.copyfile(REFERENCE, work / "takes" / "l01.wav")
            result = mounted(
                image("ANIMONIO_APP_IMAGE"),
                root,
                "lipsync",
                "--characters",
                str(characters),
                "--work",
                str(work),
                str(root / "project.yml"),
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            document = json.loads((work / "cues" / "l01.json").read_text(encoding="utf-8"))
        self.assertEqual(document["rhubarb"], VERSION)
        cues = document["cues"]
        self.assertEqual({cue["shape"] for cue in cues if cue["start"] < SILENT_UNTIL}, {"X"})
        spoken = {cue["shape"] for cue in cues if SPEECH[0] <= cue["start"] < SPEECH[1]}
        self.assertTrue(spoken & OPEN_SHAPES, spoken)
