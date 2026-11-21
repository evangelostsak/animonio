import http.client
import itertools
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import yaml

from animonio.spec.load import load
from animonio.stages.captions.align import script_words
from animonio.stages.speech import audio
from tests.repository import ROOT, cache_arguments
from tests.unit.stages.speech.fakes import closed_port

CONSOLE_SCRIPT = Path(sys.executable).parent / "animonio"
ROLE_VARS = ROOT / "roles" / "animonio" / "vars" / "main.yml"
SPEECH_IMAGE = yaml.safe_load(ROLE_VARS.read_text(encoding="utf-8"))["animonio_speech_image"]
MODELS_VOLUME = "animonio-test-speech-models"
MODELS_DIRECTORY = "/home/ubuntu/.cache/huggingface/hub"
KOKORO = "speaches-ai/Kokoro-82M-v1.0-ONNX"
WHISPER = "Systran/faster-whisper-tiny.en"
STARTUP_SECONDS = 180
DOWNLOAD_SECONDS = 1800
RATE = 24000
SILENT_BELOW = 104
MAX_PAUSE = 0.25
PROJECT = """\
format: {width: 2, height: 2, fps: 1}
voices:
  narrator: {engine: speech, model: kokoro, voice: af_heart}
  max-voice: {engine: speech, model: kokoro, voice: am_michael, settings: {speed: 1.1}}
speech: {silence_dbfs: -50.0, max_pause: 0.25}
characters:
  max: {ref: max@v1, voice: max-voice}
scenes:
  - id: intro
    lines:
      - {id: l01, voice: narrator, text: "Welcome. ... ... This line pauses in the middle."}
      - {id: l02, speaker: max, text: "Hi, I am Max."}
"""


def docker(*arguments: str) -> str:
    return subprocess.run(
        ["docker", *arguments], capture_output=True, check=True, text=True
    ).stdout.strip()


def request(port: int, method: str, path: str, timeout: float) -> tuple[int, bytes]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        connection.request(method, path)
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def wait_until_healthy(port: int) -> None:
    deadline = time.monotonic() + STARTUP_SECONDS
    while time.monotonic() < deadline:
        try:
            if request(port, "GET", "/health", 5)[0] == http.client.OK:
                return
        except (OSError, http.client.HTTPException):
            pass
        time.sleep(1)
    message = f"speaches did not become healthy within {STARTUP_SECONDS} s"
    raise AssertionError(message)


def milliseconds(stamp: str) -> int:
    hours, minutes, rest = stamp.split(":")
    seconds, millis = rest.split(",")
    return ((int(hours) * 60 + int(minutes)) * 60 + int(seconds)) * 1000 + int(millis)


def longest_pause(samples: tuple[int, ...]) -> int:
    return max(
        (
            len(list(run))
            for silent, run in itertools.groupby(samples, key=lambda s: abs(s) < SILENT_BELOW)
            if silent
        ),
        default=0,
    )


class SpeachesTest(unittest.TestCase):
    url: str
    directory: Path

    @classmethod
    def setUpClass(cls) -> None:
        container = docker(
            "run",
            "--detach",
            "--rm",
            "--publish",
            "127.0.0.1::8000",
            "--volume",
            f"{MODELS_VOLUME}:{MODELS_DIRECTORY}",
            *cache_arguments(),
            SPEECH_IMAGE,
        )
        cls.addClassCleanup(docker, "rm", "--force", container)
        port = int(docker("port", container, "8000/tcp").splitlines()[0].rpartition(":")[2])
        wait_until_healthy(port)
        for model in (KOKORO, WHISPER):
            status, body = request(port, "POST", f"/v1/models/{model}", DOWNLOAD_SECONDS)
            if status not in {http.client.OK, http.client.CREATED}:
                message = f"downloading {model} answered HTTP {status}: {body.decode()}"
                raise AssertionError(message)
        cls.url = f"http://127.0.0.1:{port}"

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        self.project = self.directory / "project.yml"
        self.project.write_text(PROJECT, encoding="utf-8")

    def engines(self, url: str, model: str = KOKORO, whisper: str = WHISPER) -> Path:
        path = self.directory / "engines.yml"
        path.write_text(
            f"engines:\n  speech: {{url: '{url}', timeout: 300, "
            f"models: {{kokoro: '{model}', whisper: '{whisper}'}}}}\n"
            "transcription: {engine: speech, model: whisper}\n",
            encoding="utf-8",
        )
        return path

    def run_command(self, command: str, *options: str) -> subprocess.CompletedProcess[str]:
        work = self.directory / "work"
        return subprocess.run(
            [str(CONSOLE_SCRIPT), command, *options, "--work", str(work), str(self.project)],
            capture_output=True,
            check=False,
            text=True,
        )

    def speak(self, engines: Path) -> subprocess.CompletedProcess[str]:
        return self.run_command("speak", "--engines", str(engines))

    def captions(self, engines: Path) -> subprocess.CompletedProcess[str]:
        return self.run_command("captions", "--engines", str(engines))

    def test_every_line_becomes_a_trimmed_wav_take_with_its_duration(self) -> None:
        result = self.speak(self.engines(self.url))
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertTrue(result.stdout.endswith(": 2 synthesised, 0 from the cache\n"))
        manifest = json.loads((self.directory / "work" / "takes.json").read_text(encoding="utf-8"))
        self.assertEqual(list(manifest), ["l01", "l02"])
        for line, entry in manifest.items():
            with self.subTest(line=line):
                take = audio.decode((self.directory / "work" / entry["take"]).read_bytes())
                self.assertEqual(take.rate, RATE)
                self.assertEqual(entry["duration"], take.duration)
                self.assertGreater(take.duration, 0.5)
                edges = (abs(take.samples[0]), abs(take.samples[-1]))
                self.assertGreaterEqual(min(edges), SILENT_BELOW)
                self.assertLessEqual(longest_pause(take.samples), round(MAX_PAUSE * RATE))

    def test_unchanged_lines_send_no_request_and_a_changed_line_is_spoken_again(self) -> None:
        self.assertEqual(self.speak(self.engines(self.url)).returncode, 0)
        offline = self.speak(self.engines(f"http://127.0.0.1:{closed_port()}"))
        self.assertTrue(offline.stdout.endswith(": 0 synthesised, 2 from the cache\n"), offline)
        changed_text = PROJECT.replace("Hi, I am Max.", "Bye for now.")
        self.project.write_text(changed_text, encoding="utf-8")
        changed = self.speak(self.engines(self.url))
        self.assertTrue(changed.stdout.endswith(": 1 synthesised, 1 from the cache\n"), changed)

    def test_an_unknown_voice_fails_naming_the_voice_and_the_engine(self) -> None:
        self.project.write_text(PROJECT.replace("af_heart", "zz_nobody"), encoding="utf-8")
        result = self.speak(self.engines(self.url))
        self.assertEqual(result.returncode, 1)
        self.assertTrue(
            result.stderr.startswith(f"{self.project}: line l01: voice 'narrator' at {self.url}: "),
            result.stderr,
        )

    def test_a_model_the_engine_has_not_installed_fails_with_the_engine_answer(self) -> None:
        result = self.speak(self.engines(self.url, model="speaches-ai/not-installed"))
        self.assertEqual(result.returncode, 1)
        self.assertIn(": the engine answered HTTP 404: ", result.stderr)
        self.assertIn("is not installed locally", result.stderr)

    def test_every_word_is_timed_in_script_spelling_and_captioned_inside_its_line(self) -> None:
        engines = self.engines(self.url)
        self.assertEqual(self.speak(engines).returncode, 0)
        self.assertEqual(self.run_command("timeline").returncode, 0)
        result = self.captions(engines)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.endswith(": 2 transcribed, 0 from the cache\n"), result)
        work = self.directory / "work"
        takes = json.loads((work / "takes.json").read_text(encoding="utf-8"))
        words = json.loads((work / "words.json").read_text(encoding="utf-8"))
        project = load(self.project)
        for line in project.scenes[0].lines:
            with self.subTest(line=line.id):
                timed = words[line.id]["words"]
                self.assertEqual([word["text"] for word in timed], script_words(line.text))
                for word in timed:
                    self.assertLessEqual(0, word["start"])
                    self.assertLessEqual(word["start"], word["end"])
                    self.assertLessEqual(word["end"], round(takes[line.id]["duration"], 3))
        timeline = json.loads((work / "timeline.json").read_text(encoding="utf-8"))
        spans = [
            (line["start"] * 1000 / timeline["fps"], line["end"] * 1000 / timeline["fps"])
            for line in timeline["scenes"][0]["lines"]
        ]
        for cue in (work / "captions.srt").read_text(encoding="utf-8").split("\n\n"):
            start, end = (milliseconds(stamp) for stamp in cue.splitlines()[1].split(" --> "))
            with self.subTest(cue=cue):
                self.assertTrue(any(low - 1 <= start <= end <= high + 1 for low, high in spans))
        offline = self.captions(self.engines(f"http://127.0.0.1:{closed_port()}"))
        self.assertTrue(offline.stdout.endswith(": 0 transcribed, 2 from the cache\n"), offline)

    def test_a_take_that_no_longer_says_its_line_is_reported_as_a_likely_bad_take(self) -> None:
        engines = self.engines(self.url)
        self.assertEqual(self.speak(engines).returncode, 0)
        self.assertEqual(self.run_command("timeline").returncode, 0)
        changed = PROJECT.replace("Hi, I am Max.", "Bye for now, see you soon.")
        self.project.write_text(changed, encoding="utf-8")
        result = self.captions(engines)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"{self.project}: line l02: likely bad take, word error rate ", result.stderr)

    def test_a_transcription_model_the_engine_has_not_installed_fails_naming_the_line(
        self,
    ) -> None:
        self.assertEqual(self.speak(self.engines(self.url)).returncode, 0)
        self.assertEqual(self.run_command("timeline").returncode, 0)
        result = self.captions(self.engines(self.url, whisper="Systran/not-installed"))
        self.assertEqual(result.returncode, 1)
        self.assertTrue(
            result.stderr.startswith(
                f"{self.project}: line l01: transcription at {self.url}: "
                "the engine answered HTTP 404: "
            ),
            result.stderr,
        )
