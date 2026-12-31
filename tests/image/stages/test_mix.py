import copy
import json
import math
import re
import shutil
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

import numpy as np
import yaml

from animonio.spec.load import load
from animonio.stages.audio.graph import RATE
from animonio.stages.audio.loudness import Loudness, summary
from animonio.stages.speech.audio import encode
from animonio.stages.speech.speak import CACHE, key
from animonio.stages.timeline.layout import Layout, write
from tests.image.containers import checked, image, offline
from tests.image.stages.media import REFERENCE, TAKE, chord
from tests.repository import ROOT
from tests.unit.character.samples.drawings import png

type Samples = np.ndarray[tuple[int, ...], np.dtype[np.float32]]

REPORT = re.compile(
    r"(?P<path>\S+): (?P<frames>\d+) frames at (?P<fps>\d+) fps, (?P<integrated>\S+) LUFS, "
    r"(?P<true_peak>\S+) dBTP(?:; voice above the music: (?P<speaking>\S+) dB while speaking, "
    r"(?P<between>\S+) dB between lines)?\n"
)
PEAK = re.compile(r"Overall.*?Peak level dB: (\S+)", re.DOTALL)
VOICE = {"narrator": {"engine": "speech", "model": "kokoro", "voice": "am_michael"}}
LINES = [
    {"id": "l01", "voice": "narrator", "text": "Hi there, I am Max, and I love a good story."},
    {"id": "l02", "voice": "narrator", "text": "Hi there, I am Max, and I love a good story."},
]
DIALOGUE = {
    "format": {"width": 64, "height": 48, "fps": 30},
    "voices": VOICE,
    "assets": {"bed": "music.mp3"},
    "music": {"asset": "bed"},
    "scenes": [{"id": "intro", "lines": LINES}, {"id": "outro", "min_duration": 2.0}],
}
VOICE_ONLY = {
    "format": {"width": 64, "height": 48, "fps": 25},
    "loudness": {"integrated_lufs": -20.0, "true_peak_dbtp": -3.0},
    "voices": VOICE,
    "scenes": [{"id": "intro", "lines": LINES}],
}
MUSIC_ONLY = {
    "format": {"width": 64, "height": 48, "fps": 24},
    "assets": {"bed": "music.mp3"},
    "music": {"asset": "bed"},
    "scenes": [{"id": "title", "min_duration": 2.0}],
}
MODEL = "kokoro-model"
SPEECH = {"url": "http://127.0.0.1:9", "timeout": 5, "models": {"kokoro": MODEL}}
RECORDINGS = {
    "quiet.m4a": "-af volume=-20dB -ac 2 -ar 44100",
    "loud.flac": "-af volume=6dB,alimiter=limit=0.9 -ar 96000 -sample_fmt s32",
    "short.ogg": "-ss 1.3 -t 0.25 -af volume=-10dB",
}
RECORDED: dict[str, Any] = {
    "format": {"width": 64, "height": 48, "fps": 25},
    "voices": VOICE,
    "people": {"ann": {"name": "Ann Miller", "agreed_to": "Tests of Animonio"}},
    "scenes": [
        {
            "id": "intro",
            "lines": [
                {"id": "engine", "voice": "narrator", "text": "Hi there."},
                *(
                    {
                        "id": Path(name).stem,
                        "text": "Hi there.",
                        "recording": {"file": name, "by": "ann"},
                    }
                    for name in RECORDINGS
                ),
            ],
        }
    ],
}

LOW, HIGH = 150, 1000
CUT_SECONDS = 0.1
BURST = f"0.8*cos(2*PI*2000*t)*exp(-60*t):s=48000:d={CUT_SECONDS}"
SOUNDS = {
    "low.ogg": f"0.5*sin(2*PI*{LOW}*t):s=44100:d=2",
    "high.opus": f"0.1*sin(2*PI*{HIGH}*t):s=48000:d=2",
    "step.flac": BURST,
    "ding.wav": BURST,
    "music.mp3": "0.2*sin(2*PI*330*t):s=44100:d=3",
}
WALK = {"line": "l01", "after": 0.4, "go": {"x": 0.7}}
SOUNDSCAPE: dict[str, Any] = {
    "format": {"width": 64, "height": 48, "fps": 25},
    "voices": VOICE,
    "characters": {"max": {"ref": "dummy@v2", "voice": "narrator"}},
    "assets": {Path(name).stem: name for name in SOUNDS},
    "music": {"asset": "music", "gain": 0.1},
    "scenes": [
        {
            "id": "forest",
            "min_duration": 9.0,
            "elements": [{"type": "character", "character": "max", "acts": [WALK]}],
            "lines": LINES[:1],
            "ambience": {"asset": "low", "gain": 0.2},
            "footsteps": {"asset": "step", "gain": 0.5},
            "sounds": [
                {"asset": "ding"},
                {"line": "l01", "asset": "ding"},
                {"line": "l01", "after": 0.75, "asset": "ding", "gain": 0.25},
            ],
        },
        {
            "id": "river",
            "min_duration": 3.0,
            "ambience": {"asset": "high", "gain": 0.2},
            "sounds": [{"after": 1.5, "asset": "ding", "gain": 0.25}],
        },
        {"id": "end", "min_duration": 5.0},
    ],
}


@dataclass(frozen=True)
class Run:
    work: Path
    laid: Layout
    report: dict[str, str | Any]

    def start(self, line: int) -> float:
        timed = [timed for scene in self.laid.scenes for timed in scene.lines][line]
        return timed.start / self.laid.fps

    @property
    def samples(self) -> int:
        return self.laid.frames * 48000 // self.laid.fps


def stderr(directory: Path, *arguments: str) -> str:
    result = offline(
        image("ANIMONIO_APP_IMAGE"), directory, "ffmpeg", "-hide_banner", "-nostats", *arguments
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return result.stderr


def loudness(audio: Path) -> Loudness:
    return summary(
        stderr(audio.parent, "-i", str(audio), "-af", "ebur128=peak=true", "-f", "null", "-")
    )


def peak(audio: Path, start: float, end: float) -> float:
    chain = (
        f"atrim=start={start}:end={end},astats=measure_perchannel=none:measure_overall=Peak_level"
    )
    printed = stderr(audio.parent, "-i", str(audio), "-af", chain, "-f", "null", "-")
    found = PEAK.search(printed)
    if found is None:
        raise AssertionError(printed)
    return float(found.group(1))


def heard(stem: Path) -> Samples:
    """Returns the samples of a stem, which Python's own wave module cannot read as floats."""
    data = stem.read_bytes()
    samples = np.frombuffer(data, "<f4", offset=data.index(b"data") + 8)
    return samples.reshape(-1, 2)


def tone(samples: Samples, pitch: int, time: float) -> float:
    """Returns how loud a tone is in the 0.2 seconds around a time."""
    start = round((time - 0.1) * RATE)
    part = samples[start : start + RATE // 5, 0]
    wave = np.exp(-2j * np.pi * pitch * np.arange(len(part)) / RATE)
    return float(2 * np.abs(np.mean(part * wave)))


def stream(audio: Path) -> dict[str, Any]:
    probed = checked(
        audio.parent,
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "stream=codec_name,sample_rate,channels,duration_ts",
        "-of",
        "json",
        str(audio),
    )
    found: dict[str, Any] = json.loads(probed)["streams"][0]
    return found


def mixed(root: Path, name: str, document: dict[str, Any]) -> Run:
    project, work = root / f"{name}.yml", root / name
    project.write_text(yaml.safe_dump(document), encoding="utf-8")
    (work / "takes").mkdir(parents=True)
    takes = {}
    for scene in document["scenes"]:
        for line in scene.get("lines", []):
            (work / "takes" / f"{line['id']}.wav").write_bytes(encode(TAKE))
            takes[line["id"]] = {"take": f"takes/{line['id']}.wav", "duration": TAKE.duration}
    (work / "takes.json").write_text(json.dumps(takes), encoding="utf-8")
    laid = write(load(project), work).layout
    arguments = ("--work", str(work), str(project))
    if "characters" in document:
        checked(root, "animonio", "compose", "--characters", str(root), *arguments)
    printed = checked(root, "animonio", "mix", *arguments)
    reported = REPORT.fullmatch(printed)
    if reported is None:
        raise AssertionError(printed)
    return Run(work, laid, reported.groupdict())


class MixCommandTest(unittest.TestCase):
    workspace: ClassVar[tempfile.TemporaryDirectory[str]]
    dialogue: ClassVar[Run]
    voice_only: ClassVar[Run]
    music_only: ClassVar[Run]

    @classmethod
    def setUpClass(cls) -> None:
        cls.workspace = tempfile.TemporaryDirectory()
        root = Path(cls.workspace.name)
        chord(root / "music.mp3")
        cls.dialogue = mixed(root, "dialogue", DIALOGUE)
        cls.voice_only = mixed(root, "voice-only", VOICE_ONLY)
        cls.music_only = mixed(root, "music-only", MUSIC_ONLY)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.workspace.cleanup()

    @property
    def runs(self) -> tuple[Run, ...]:
        return (self.dialogue, self.voice_only, self.music_only)

    def test_the_mix_and_its_stems_last_exactly_as_long_as_the_timeline(self) -> None:
        for run in self.runs:
            for audio, codec in (
                (run.work / "mix.wav", "pcm_s16le"),
                (run.work / "stems" / "voice.wav", "pcm_f32le"),
            ):
                with self.subTest(audio=audio):
                    self.assertEqual(
                        stream(audio),
                        {
                            "codec_name": codec,
                            "sample_rate": "48000",
                            "channels": 2,
                            "duration_ts": run.samples,
                        },
                    )
            with self.subTest(run=run.work.name):
                self.assertEqual(run.report["frames"], str(run.laid.frames))

    def test_the_mix_meets_the_loudness_targets_it_reports(self) -> None:
        for run, integrated, true_peak in (
            (self.dialogue, -16.0, -1.5),
            (self.voice_only, -20.0, -3.0),
            (self.music_only, -16.0, -1.5),
        ):
            with self.subTest(run=run.work.name):
                measured = loudness(run.work / "mix.wav")
                self.assertAlmostEqual(measured.integrated, integrated, delta=0.5)
                self.assertLessEqual(measured.true_peak, true_peak)
                reported = (float(run.report["integrated"]), float(run.report["true_peak"]))
                self.assertEqual(reported, (measured.integrated, measured.true_peak))

    def test_every_take_starts_at_the_start_of_its_line(self) -> None:
        voice = self.dialogue.work / "stems" / "voice.wav"
        for line in (0, 1):
            start = self.dialogue.start(line)
            with self.subTest(line=line):
                self.assertLess(peak(voice, start - 0.3, start - 0.01), -90)
                self.assertGreater(peak(voice, start, start + 0.3), -40)

    def test_the_voice_sits_well_above_the_ducked_music_while_speaking(self) -> None:
        speaking = float(self.dialogue.report["speaking"])
        between = float(self.dialogue.report["between"])
        self.assertGreaterEqual(speaking, 16)
        self.assertLessEqual(speaking, 20)
        self.assertGreater(speaking - between, 2)

    def test_the_music_loops_through_the_timeline_and_fades_out(self) -> None:
        music = self.dialogue.work / "stems" / "music.wav"
        end = self.dialogue.laid.frames / self.dialogue.laid.fps
        self.assertGreater(peak(music, 7.0, 7.5), -60)
        self.assertGreater(peak(music, end - 2.5, end - 2.0), -40)
        self.assertLess(peak(music, end - 0.01, end), -40)

    def test_a_project_without_music_mixes_the_voice_alone(self) -> None:
        self.assertIsNone(self.voice_only.report["speaking"])
        self.assertFalse((self.voice_only.work / "stems" / "music.wav").exists())
        self.assertIsNone(self.music_only.report["speaking"])


class RecordingTest(unittest.TestCase):
    root: ClassVar[Path]
    project: ClassVar[Path]
    work: ClassVar[Path]
    laid: ClassVar[Layout]
    spoken: ClassVar[str]

    @classmethod
    def setUpClass(cls) -> None:
        workspace = tempfile.TemporaryDirectory()
        cls.addClassCleanup(workspace.cleanup)
        cls.root = Path(workspace.name)
        cls.project, cls.work = cls.root / "project.yml", cls.root / "work"
        for name, options in RECORDINGS.items():
            made = ("-i", str(cls.root / "take.wav"), *options.split(), str(cls.root / name))
            (cls.root / "take.wav").write_bytes(REFERENCE.read_bytes())
            checked(cls.root, "ffmpeg", "-v", "error", *made)
        cls.project.write_text(yaml.safe_dump(RECORDED), encoding="utf-8")
        engines = {"engines": {"speech": SPEECH}}
        (cls.root / "engines.yml").write_text(yaml.safe_dump(engines), encoding="utf-8")
        loaded = load(cls.project)
        text = loaded.scenes[0].lines[0].text
        cached = cls.work / CACHE / f"{key(loaded.voices['narrator'], MODEL, text)}.wav"
        cached.parent.mkdir(parents=True)
        cached.write_bytes(REFERENCE.read_bytes())
        arguments = ("--work", str(cls.work), str(cls.project))
        named = ("--engines", str(cls.root / "engines.yml"))
        cls.spoken = checked(cls.root, "animonio", "speak", *named, *arguments)
        cls.laid = write(loaded, cls.work).layout
        checked(cls.root, "animonio", "mix", *arguments)

    def test_recordings_of_every_format_become_takes_without_an_engine(self) -> None:
        said = f"{self.work / 'takes.json'}: 0 synthesised, 1 from the cache, 3 recorded\n"
        self.assertEqual(self.spoken, said)
        takes = json.loads((self.work / "takes.json").read_text(encoding="utf-8"))
        for line in ("quiet", "loud"):
            with self.subTest(line=line):
                self.assertAlmostEqual(takes[line]["duration"], TAKE.duration, delta=0.1)
        self.assertLess(takes["short"]["duration"], 0.3)

    def test_recordings_are_as_loud_in_the_mix_as_the_lines_of_an_engine(self) -> None:
        voice = self.work / "stems" / "voice.wav"
        levels = {}
        for timed in self.laid.scenes[0].lines:
            start, end = timed.start / self.laid.fps, timed.end / self.laid.fps
            chain = f"atrim={start}:{end},aloop=9:{2**31 - 1},ebur128=peak=true"
            printed = stderr(self.work, "-i", str(voice), "-af", chain, "-f", "null", "-")
            levels[timed.id] = summary(printed).integrated
        for line, delta in (("quiet", 0.5), ("loud", 0.5), ("short", 1.5)):
            with self.subTest(line=line):
                self.assertAlmostEqual(levels[line], levels["engine"], delta=delta)

    def test_validate_names_the_line_of_a_recording_that_is_missing_or_unknown(self) -> None:
        arguments = ("--characters", str(self.root))
        self.assertEqual(
            checked(self.root, "animonio", "validate", *arguments, str(self.project)),
            f"{self.project}: valid\n",
        )
        at = "scenes[0].lines[1].recording"
        (self.root / "notes.wav").write_text("no sound", encoding="utf-8")
        for recording, problem in (
            ({"file": "quiet.m4a"}, f"{at}.by: line quiet: nobody is named"),
            ({"file": "gone.wav", "by": "ann"}, f"{at}.file: line quiet: 'gone.wav' is not a file"),
            ({"file": "notes.wav", "by": "ann"}, f"{at}.file: line quiet: 'notes.wav' is no read"),
        ):
            with self.subTest(recording=recording):
                broken = self.root / "broken.yml"
                document = copy.deepcopy(RECORDED)
                document["scenes"][0]["lines"][1]["recording"] = recording
                broken.write_text(yaml.safe_dump(document), encoding="utf-8")
                app = image("ANIMONIO_APP_IMAGE")
                result = offline(app, self.root, "animonio", "validate", *arguments, str(broken))
                self.assertEqual((result.returncode, result.stdout), (1, ""))
                self.assertTrue(result.stderr.startswith(f"{broken}: {problem}"), result.stderr)


class SoundscapeTest(unittest.TestCase):
    root: ClassVar[Path]
    run_: ClassVar[Run]
    ambience: ClassVar[Samples]
    effects: ClassVar[Samples]

    @classmethod
    def setUpClass(cls) -> None:
        workspace = tempfile.TemporaryDirectory()
        cls.addClassCleanup(workspace.cleanup)
        cls.root = Path(workspace.name)
        for name, source in SOUNDS.items():
            made = ("-f", "lavfi", "-i", f"aevalsrc={source}", str(cls.root / name))
            checked(cls.root, "ffmpeg", "-v", "error", *made)
        shutil.copytree(ROOT / "characters" / "dummy" / "v2", cls.root / "dummy" / "v2")
        cls.run_ = mixed(cls.root, "soundscape", SOUNDSCAPE)
        stems = cls.run_.work / "stems"
        cls.ambience, cls.effects = heard(stems / "ambience.wav"), heard(stems / "effects.wav")

    def cut(self, scene: int) -> float:
        """Returns when a scene ends, in seconds."""
        return self.run_.laid.scenes[scene].end / self.run_.laid.fps

    def tone(self, pitch: int, time: float) -> float:
        return tone(self.ambience, pitch, time)

    def test_the_mix_of_every_sound_meets_the_loudness_targets(self) -> None:
        measured = loudness(self.run_.work / "mix.wav")
        self.assertAlmostEqual(measured.integrated, -16.0, delta=0.5)
        self.assertLessEqual(measured.true_peak, -1.5)
        self.assertEqual(
            sorted(path.name for path in (self.run_.work / "stems").iterdir()),
            ["ambience.wav", "effects.wav", "music.wav", "voice.wav"],
        )
        self.assertEqual({len(self.ambience), len(self.effects)}, {self.run_.samples})

    def test_an_ambience_loops_through_its_scene_and_fades_over_into_the_next(self) -> None:
        first, second = self.cut(0), self.cut(1)
        low, high = self.tone(LOW, first - 0.7), self.tone(HIGH, first + 1.5)
        self.assertGreater(min(low, high), 0.005)
        self.assertAlmostEqual(self.tone(LOW, first - 1.7) / low, 1, delta=0.05)
        for time, lower, higher in (
            (first - 0.7, 1, 0),
            (first, math.sqrt(0.5), math.sqrt(0.5)),
            (first + 0.7, 0, 1),
            (second - 0.7, 0, 1),
            (second, 0, math.sqrt(0.5)),
            (second + 0.7, 0, 0),
        ):
            with self.subTest(time=time):
                self.assertAlmostEqual(self.tone(LOW, time) / low, lower, delta=0.05)
                self.assertAlmostEqual(self.tone(HIGH, time) / high, higher, delta=0.05)

    def test_the_ambience_is_ducked_under_the_voice(self) -> None:
        spoken = self.run_.start(0) + 0.5
        self.assertLess(self.tone(LOW, spoken), 0.6 * self.tone(LOW, self.cut(0) - 0.7))

    def test_the_ambience_keeps_one_level_in_the_mix_once_nobody_speaks(self) -> None:
        mixed = self.root / "mix-as-floats.wav"
        written = ("-i", str(self.run_.work / "mix.wav"), "-c:a", "pcm_f32le", str(mixed))
        checked(self.root, "ffmpeg", "-v", "error", *written)
        silence = self.run_.start(0) + TAKE.duration + 1
        levels = [tone(heard(mixed), LOW, time) for time in np.arange(silence, 8.3, 0.5)]
        self.assertGreater(min(levels), 0.01)
        self.assertAlmostEqual(max(levels) / min(levels), 1, delta=0.03)

    def test_steps_and_effects_play_to_the_sample_at_their_own_level_under_the_voice(self) -> None:
        steps = json.loads((self.run_.work / "steps.json").read_text(encoding="utf-8"))
        self.assertEqual((steps["river"], steps["end"]), ([], []))
        self.assertGreaterEqual(len(steps["forest"]), 3)
        line = self.run_.start(0)
        self.assertLess(steps["forest"][-1], line + TAKE.duration)
        strikes = [
            (0, 0.5),
            (line, 0.5),
            (line + 0.75, 0.25),
            (self.cut(0) + 1.5, 0.25),
            *((time, 0.5) for time in steps["forest"]),
        ]
        rest = np.abs(self.effects).max(axis=1)
        for time, gain in strikes:
            with self.subTest(time=time):
                start = round(time * RATE)
                self.assertAlmostEqual(float(rest[start]), gain * 10 ** (-9 / 20), delta=0.001)
                rest[start : start + round(CUT_SECONDS * RATE)] = 0
        self.assertEqual(float(rest.max()), 0)

    def test_validate_reads_every_format_and_names_every_sound_that_it_cannot_hear(self) -> None:
        project = self.root / "soundscape.yml"
        arguments = ("--characters", str(self.root), str(project))
        self.assertEqual(
            checked(self.root, "animonio", "validate", *arguments), f"{project}: valid\n"
        )
        broken = self.root / "broken.yml"
        names = {**SOUNDSCAPE["assets"], "low": "notes.ogg", "step": "picture.png"}
        broken.write_text(yaml.safe_dump({**SOUNDSCAPE, "assets": names}), encoding="utf-8")
        (self.root / "notes.ogg").write_text("no sound", encoding="utf-8")
        (self.root / "picture.png").write_bytes(png(8, 8, 6, []))
        app = image("ANIMONIO_APP_IMAGE")
        result = offline(app, self.root, "animonio", "validate", *arguments[:2], str(broken))
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        low, step = result.stderr.splitlines()
        expected = f"{broken}: assets.low: 'notes.ogg' is no readable sound: ffprobe exited with "
        self.assertTrue(low.startswith(expected), low)
        self.assertEqual(step, f"{broken}: assets.step: 'picture.png' holds no sound")
