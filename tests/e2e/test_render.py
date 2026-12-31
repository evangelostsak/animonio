import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from typing import Any, ClassVar

import yaml

from tests.repository import ROOT, cache_arguments

APP_IMAGE = os.environ["ANIMONIO_APP_IMAGE"]
ROLE_VARS = ROOT / "roles" / "animonio" / "vars" / "main.yml"
SPEECH_IMAGE = yaml.safe_load(ROLE_VARS.read_text(encoding="utf-8"))["animonio_speech_image"]
MODELS_VOLUME = "animonio-test-speech-models"
MODELS_DIRECTORY = "/home/ubuntu/.cache/huggingface/hub"
MODELS = ("speaches-ai/Kokoro-82M-v1.0-ONNX", "Systran/faster-whisper-tiny.en")
ENGINES = {
    "engines": {
        "speech": {
            "url": "http://speech:8000",
            "timeout": 600,
            "models": {"kokoro": MODELS[0], "whisper": MODELS[1]},
        }
    },
    "transcription": {"engine": "speech", "model": "whisper"},
}
EXAMPLES = sorted(path.parent.name for path in (ROOT / "examples").glob("*/project.yml"))
CHANGED = "narrated-explainer"
HEARD = "forest-walk"
OWN = "own-moves"
SPEAKING = "speaking-dummy"
SHRUG = "actions/two-legged/shrug.yml"
STAGES = ["validate", "speak", "align", "lip-sync", "timeline", "compose", "mix"]
LATER = ["render", "mux", "verify"]
STARTUP_SECONDS = 180
DOWNLOAD_SECONDS = 1800
RENDER_SECONDS = 1800
CHORD = "+".join(f"0.2*sin(2*PI*{pitch}*t)" for pitch in (220, 277, 330))
GOLDEN = ROOT / "tests" / "e2e" / "golden"
SIMILAR = 0.98
SSIM = re.compile(r"SSIM .* All:([0-9.]+) ")
UPDATE = os.environ.get("ANIMONIO_GOLDEN_UPDATE") == "true"


def docker(*arguments: str) -> str:
    return subprocess.run(
        ["docker", *arguments], capture_output=True, check=True, text=True
    ).stdout.strip()


def speech_ready(container: str) -> None:
    deadline = time.monotonic() + STARTUP_SECONDS
    while time.monotonic() < deadline:
        health = subprocess.run(
            [
                "docker",
                "exec",
                container,
                "curl",
                "--fail",
                "--silent",
                "http://127.0.0.1:8000/health",
            ],
            capture_output=True,
            check=False,
        )
        if health.returncode == 0:
            return
        time.sleep(1)
    message = f"speaches did not become healthy within {STARTUP_SECONDS} s"
    raise AssertionError(message)


def download(container: str, model: str) -> None:
    docker(
        "exec",
        container,
        "curl",
        "--fail",
        "--silent",
        "--show-error",
        "--max-time",
        str(DOWNLOAD_SECONDS),
        "--request",
        "POST",
        f"http://127.0.0.1:8000/v1/models/{model}",
    )


@unittest.skipUnless(EXAMPLES, "examples/ holds no project")
class RenderTest(unittest.TestCase):
    root: ClassVar[Path]
    network: ClassVar[str]
    first: ClassVar[dict[str, subprocess.CompletedProcess[str]]]
    frames: ClassVar[dict[str, list[Path]]]
    runs: ClassVar[dict[str, subprocess.CompletedProcess[str]]]
    video_stamp: ClassVar[int]
    second_stamp: ClassVar[int]

    @classmethod
    def setUpClass(cls) -> None:
        workspace = tempfile.TemporaryDirectory()
        cls.addClassCleanup(workspace.cleanup)
        cls.root = Path(workspace.name)
        cls.network = f"animonio-e2e-{uuid.uuid4().hex[:12]}"
        docker("network", "create", cls.network)
        cls.addClassCleanup(docker, "network", "rm", cls.network)
        speech = docker(
            "run",
            *("--detach", "--rm", "--network", cls.network, "--network-alias", "speech"),
            *("--volume", f"{MODELS_VOLUME}:{MODELS_DIRECTORY}", *cache_arguments()),
            SPEECH_IMAGE,
        )
        cls.addClassCleanup(docker, "rm", "--force", speech)
        if cache_arguments():
            docker("network", "connect", "bridge", speech)
        speech_ready(speech)
        for model in MODELS:
            download(speech, model)
        shutil.copytree(ROOT / "examples", cls.root / "examples")
        for folder in ("characters/dummy", "characters/companions/dummy", "environments/forest"):
            for version in (ROOT / folder).glob("v*"):
                shutil.copytree(version, cls.root / folder / version.name)
        (cls.root / "engines.yml").write_text(yaml.safe_dump(ENGINES), encoding="utf-8")
        cls.first = {name: cls.render(name, name, cls.network) for name in EXAMPLES}
        cls.frames = {name: cls.sampled(name) for name in EXAMPLES}
        cls.runs = {}
        example = CHANGED
        cls.video_stamp = cls.video(example).stat().st_mtime_ns
        cls.runs["again"] = cls.render(example, "again", "none")
        cls.second_stamp = cls.video(example).stat().st_mtime_ns
        cls.add_music(example)
        cls.runs["music"] = cls.render(example, "music", "none")
        cls.runs["from"] = cls.render(example, "from", "none", "--from", "mux")
        strict = {"verification": {"warn_silence": 0.1, "fail_silence": 0.2}}
        cls.edit(example, strict)
        cls.runs["strict"] = cls.render(example, "strict", "none")
        cls.edit(example, {"verification": {}})
        cls.reword(example)
        cls.runs["offline"] = cls.render(example, "offline", "none")
        for sound in ("ambience", "sounds"):
            cls.quieten(HEARD, sound)
            cls.runs[sound] = cls.render(HEARD, sound, "none")
        shrug = cls.root / "examples" / SHRUG
        shrug.write_text(
            shrug.read_text(encoding="utf-8").replace("head: {x: 4}", "head: {x: 9}"),
            encoding="utf-8",
        )
        cls.runs["shrug"] = cls.render(OWN, "shrug", "none")
        cls.record(SPEAKING, {"meadow-1": "meadow-1", "meadow-2": "meadow-1"})
        cls.runs["recorded"] = cls.render(SPEAKING, "recorded", cls.network)

    @classmethod
    def quieten(cls, example: str, sound: str) -> None:
        project = yaml.safe_load(cls.project(example).read_text(encoding="utf-8"))
        scene = next(scene for scene in project["scenes"] if scene.get(sound))
        heard = scene[sound][0] if isinstance(scene[sound], list) else scene[sound]
        heard["gain"] = 0.1
        cls.edit(example, {"scenes": project["scenes"]})

    @classmethod
    def sampled(cls, example: str) -> list[Path]:
        forward = cls.root / "work" / example / "verify" / "forward"
        shots = sorted(forward.glob("at-*s.png"), key=lambda shot: float(shot.name[3:-5]))
        kept = cls.root / "frames" / example
        kept.mkdir(parents=True)
        return [
            Path(shutil.copyfile(shot, kept / f"frame-{number}.png"))
            for number, shot in enumerate(shots, start=1)
        ]

    @classmethod
    def video(cls, example: str) -> Path:
        return cls.root / "work" / example / "video.mp4"

    @classmethod
    def project(cls, example: str) -> Path:
        return cls.root / "examples" / example / "project.yml"

    @classmethod
    def output(cls, name: str) -> Path:
        return cls.root / "out" / f"{name}.mp4"

    @classmethod
    def render(
        cls, example: str, name: str, network: str, *options: str
    ) -> subprocess.CompletedProcess[str]:
        root = cls.root
        return subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                *("--network", network, "--user", f"{os.getuid()}:{os.getgid()}"),
                *("--volume", f"{root}:{root}"),
                APP_IMAGE,
                "render",
                *("--engines", str(root / "engines.yml")),
                *("--characters", str(root / "characters")),
                *("--environments", str(root / "environments")),
                *("--workspace", str(root / "examples")),
                *("--work", str(root / "work" / example), "--workers", "2"),
                *("--output", str(cls.output(name)), *options),
                str(cls.project(example)),
            ],
            capture_output=True,
            check=False,
            text=True,
            timeout=RENDER_SECONDS,
        )

    @classmethod
    def ffmpeg(cls, *arguments: str) -> None:
        subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                *("--network", "none", "--user", f"{os.getuid()}:{os.getgid()}"),
                *("--volume", f"{cls.root}:{cls.root}", "--entrypoint", "ffmpeg", APP_IMAGE),
                *("-v", "error", *arguments),
            ],
            capture_output=True,
            check=True,
        )

    @classmethod
    def record(cls, example: str, said: dict[str, str]) -> None:
        """Gives lines a quiet stereo recording each.

        Args:
        said: the line whose words the recording says, by the line that it is for.
        """
        project = yaml.safe_load(cls.project(example).read_text(encoding="utf-8"))
        lines = {line["id"]: line for scene in project["scenes"] for line in scene.get("lines", [])}
        for name, words in said.items():
            take = cls.root / "work" / example / "takes" / f"{words}.wav"
            file = f"{name}.m4a"
            quiet = ("-af", "volume=-15dB", "-ac", "2", "-ar", "44100")
            cls.ffmpeg("-i", str(take), *quiet, str(cls.project(example).with_name(file)))
            lines[name]["recording"] = {"file": file, "by": "ann"}
        people = {"ann": {"name": "Ann Miller", "agreed_to": "Tests of Animonio"}}
        cls.edit(example, {"people": people, "scenes": project["scenes"]})

    @classmethod
    def add_music(cls, example: str) -> None:
        source = f"aevalsrc={CHORD}|{CHORD}:s=44100:d=4"
        cls.ffmpeg("-f", "lavfi", "-i", source, str(cls.project(example).with_name("bed.wav")))
        project = yaml.safe_load(cls.project(example).read_text(encoding="utf-8"))
        project["assets"]["bed"] = "bed.wav"
        cls.edit(example, {"assets": project["assets"], "music": {"asset": "bed", "gain": 0.25}})

    @classmethod
    def edit(cls, example: str, fields: dict[str, Any]) -> None:
        path = cls.project(example)
        project = yaml.safe_load(path.read_text(encoding="utf-8"))
        project.update(fields)
        path.write_text(yaml.safe_dump(project, sort_keys=False), encoding="utf-8")

    @classmethod
    def reword(cls, example: str) -> None:
        path = cls.project(example)
        project = yaml.safe_load(path.read_text(encoding="utf-8"))
        line = next(scene["lines"][0] for scene in project["scenes"] if scene.get("lines"))
        line["text"] = f"{line['text']} Again."
        path.write_text(yaml.safe_dump(project, sort_keys=False), encoding="utf-8")

    def report(self, name: str) -> dict[str, Any]:
        loaded: dict[str, Any] = json.loads(
            self.output(name).with_suffix(".render.json").read_text(encoding="utf-8")
        )
        return loaded

    def statuses(self, name: str) -> dict[str, str]:
        return {stage["name"]: stage["status"] for stage in self.report(name)["stages"]}

    def similarity(self, golden: Path, frame: Path) -> float:
        result = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                *("--network", "none", "--user", f"{os.getuid()}:{os.getgid()}"),
                *("--volume", f"{GOLDEN}:{GOLDEN}:ro", "--volume", f"{self.root}:{self.root}:ro"),
                *("--entrypoint", "ffmpeg", APP_IMAGE, "-hide_banner", "-nostats"),
                *("-i", str(golden), "-i", str(frame), "-lavfi", "ssim", "-f", "null", "-"),
            ],
            capture_output=True,
            check=False,
            text=True,
        )
        found = SSIM.search(result.stderr)
        if result.returncode != 0 or found is None:
            message = f"ffmpeg cannot compare {frame} with {golden}: {result.stderr[-2000:]}"
            raise AssertionError(message)
        return float(found[1])

    def test_every_example_matches_its_golden_frames(self) -> None:
        for example, frames in self.frames.items():
            golden = GOLDEN / example.replace("-", "_")
            if UPDATE:
                shutil.rmtree(golden, ignore_errors=True)
                golden.mkdir(parents=True)
                for frame in frames:
                    shutil.copyfile(frame, golden / frame.name)
                continue
            with self.subTest(example=example):
                self.assertEqual(
                    sorted(path.name for path in golden.glob("frame-*.png")),
                    [frame.name for frame in frames],
                    f"{golden} does not hold the frames of {example}; "
                    "run make test-golden-update after an intended change",
                )
                for frame in frames:
                    score = self.similarity(golden / frame.name, frame)
                    self.assertGreaterEqual(
                        score,
                        SIMILAR,
                        f"{example} {frame.name} differs from its golden frame: SSIM {score:.4f}",
                    )

    def test_every_example_renders_from_an_empty_work_directory_and_verifies(self) -> None:
        for example, result in self.first.items():
            with self.subTest(example=example):
                self.assertEqual(result.returncode, 0, result.stderr[-4000:])
                report = self.report(example)
                self.assertEqual(report["status"], "succeeded")
                self.assertEqual(self.statuses(example), dict.fromkeys([*STAGES, *LATER], "ran"))
                self.assertEqual(report["verification"]["failures"], [])
                output = self.output(example)
                self.assertEqual(output.read_bytes()[4:8], b"ftyp")
                self.assertTrue(output.with_suffix(".png").read_bytes().startswith(b"\x89PNG"))
                self.assertTrue(
                    output.with_suffix(".vtt").read_text(encoding="utf-8").startswith("WEBVTT")
                )
                self.assertIn(" --> ", output.with_suffix(".srt").read_text(encoding="utf-8"))
                self.assertEqual(report["versions"]["hyperframes"], "0.9.26")
                self.assertTrue(report["versions"]["ffmpeg"])

    def test_a_second_render_without_changes_calls_neither_the_engine_nor_the_renderer(
        self,
    ) -> None:
        again = self.runs["again"]
        self.assertEqual(again.returncode, 0, again.stderr[-4000:])
        self.assertEqual(
            self.statuses("again"),
            {"validate": "ran", **dict.fromkeys([*STAGES[1:], *LATER], "skipped")},
        )
        self.assertEqual(self.second_stamp, self.video_stamp)

    def test_a_change_to_the_music_alone_reruns_mix_mux_and_verify_without_rendering(self) -> None:
        music = self.runs["music"]
        self.assertEqual(music.returncode, 0, music.stderr[-4000:])
        ran = [name for name, status in self.statuses("music").items() if status == "ran"]
        self.assertEqual(ran, ["validate", "mix", "mux", "verify"])

    def test_a_quieter_ambience_changes_the_mix_and_a_quieter_sound_also_who_starts_at_it(
        self,
    ) -> None:
        for sound, expected in (
            ("ambience", ["validate", "mix", "mux", "verify"]),
            ("sounds", ["validate", "compose", "mix", "render", "mux", "verify"]),
        ):
            with self.subTest(sound=sound):
                changed = self.runs[sound]
                self.assertEqual(changed.returncode, 0, changed.stderr[-4000:])
                ran = [name for name, status in self.statuses(sound).items() if status == "ran"]
                self.assertEqual(ran, expected)
        loud, quiet = (
            {deed["does"] for deed in self.report(name)["acting"]["look"]}
            for name in (HEARD, "sounds")
        )
        self.assertIn("plays startle", loud)
        self.assertNotIn("plays startle", quiet)
        stems = self.root / "work" / HEARD / "stems"
        self.assertEqual(
            sorted(stem.name for stem in stems.iterdir()),
            ["ambience.wav", "effects.wav", "voice.wav"],
        )

    def test_a_changed_action_of_the_workspace_renders_again_and_the_report_names_it(self) -> None:
        changed = self.runs["shrug"]
        self.assertEqual(changed.returncode, 0, changed.stderr[-4000:])
        ran = [name for name, status in self.statuses("shrug").items() if status == "ran"]
        self.assertEqual(ran, ["validate", "compose", "render", "mux", "verify"])
        first, second = (self.report(name)["own_files"] for name in (OWN, "shrug"))
        self.assertEqual(
            sorted(first),
            [SHRUG, "movements/two-legged/nod.yml", "situations/two-legged/proud.yml"],
        )
        for named, folder in ((first, ROOT / "examples"), (second, self.root / "examples")):
            for name, digest in named.items():
                self.assertEqual(digest, hashlib.sha256((folder / name).read_bytes()).hexdigest())
        self.assertNotEqual(first[SHRUG], second[SHRUG])
        deeds = {deed["does"] for scene in self.report(OWN)["acting"].values() for deed in scene}
        self.assertIn("plays nod", deeds)
        self.assertEqual(self.report(HEARD)["own_files"], {})

    def test_recordings_replace_takes_and_one_with_other_words_is_a_likely_bad_take(self) -> None:
        recorded = self.runs["recorded"]
        self.assertEqual(recorded.returncode, 0, recorded.stderr[-4000:])
        self.assertRegex(
            recorded.stdout, r": speak: 0 synthesised, [1-9]\d* from the cache, 2 recorded\n"
        )
        statuses = self.statuses("recorded")
        self.assertEqual(statuses, dict.fromkeys([*STAGES, *LATER], "ran"))
        warned = re.findall(r"warning: line (\S+): likely bad take", recorded.stderr)
        self.assertEqual(warned, ["meadow-2"], recorded.stderr)
        self.assertIn(": lip-sync: 2 analysed, 1 from the cache\n", recorded.stdout)
        work = self.root / "work" / SPEAKING
        takes = json.loads((work / "takes.json").read_text(encoding="utf-8"))
        cues = json.loads((work / "cues" / "meadow-1.json").read_text(encoding="utf-8"))["cues"]
        self.assertAlmostEqual(cues[-1]["end"], takes["meadow-1"]["duration"], delta=0.05)
        captions = self.output("recorded").with_suffix(".srt").read_text(encoding="utf-8")
        self.assertIn("Hello, I am the dummy", captions)

    def test_from_forces_that_stage_and_every_later_one(self) -> None:
        forced = self.runs["from"]
        self.assertEqual(forced.returncode, 0, forced.stderr[-4000:])
        ran = [name for name, status in self.statuses("from").items() if status == "ran"]
        self.assertEqual(ran, ["validate", "mux", "verify"])

    def test_a_failed_verification_marks_the_render_failed_and_withholds_the_mp4(self) -> None:
        strict = self.runs["strict"]
        self.assertEqual(strict.returncode, 1, strict.stderr[-4000:])
        report = self.report("strict")
        self.assertEqual(report["status"], "failed")
        self.assertTrue(report["verification"]["failures"])
        self.assertEqual(report["withheld"], str(self.root / "work" / CHANGED / "output.mp4"))
        self.assertFalse(self.output("strict").exists())
        self.assertIn(": verify failed: no speech from ", strict.stderr)

    def test_a_failed_stage_names_the_stage_its_input_and_its_log(self) -> None:
        offline = self.runs["offline"]
        self.assertEqual(offline.returncode, 1)
        log = self.root / "work" / CHANGED / "logs" / "speak.log"
        self.assertIn(f"{self.project(CHANGED)}: speak failed: line ", offline.stderr)
        self.assertIn("at http://speech:8000: cannot reach the engine: ", offline.stderr)
        self.assertIn(f"; log: {log}\n", offline.stderr)
        self.assertEqual(self.report("offline")["failure"]["stage"], "speak")
        self.assertFalse(self.output("offline").exists())
