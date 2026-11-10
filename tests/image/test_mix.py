import json
import re
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

import yaml

from animonio.spec.load import load
from animonio.spec.models import Speech
from animonio.stages.audio.loudness import Loudness, summary
from animonio.stages.speech.audio import decode, encode, trim
from animonio.stages.timeline.layout import Layout, write
from tests.image.containers import checked, image, offline

REFERENCE = Path(__file__).with_name("reference-take.wav")
TRIMMED = Speech()
TAKE = trim(decode(REFERENCE.read_bytes()), TRIMMED.silence_dbfs, TRIMMED.max_pause)
CHORD = "+".join(f"0.2*sin(2*PI*{pitch}*t)" for pitch in (220, 277, 330))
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


class MixCommandTest(unittest.TestCase):
    workspace: ClassVar[tempfile.TemporaryDirectory[str]]
    dialogue: ClassVar[Run]
    voice_only: ClassVar[Run]
    music_only: ClassVar[Run]

    @classmethod
    def setUpClass(cls) -> None:
        cls.workspace = tempfile.TemporaryDirectory()
        root = Path(cls.workspace.name)
        music = root / "music.mp3"
        chord = f"aevalsrc={CHORD}|{CHORD}:s=44100:d=3"
        checked(root, "ffmpeg", "-v", "error", "-f", "lavfi", "-i", chord, str(music))
        cls.dialogue = cls.mixed(root, "dialogue", DIALOGUE)
        cls.voice_only = cls.mixed(root, "voice-only", VOICE_ONLY)
        cls.music_only = cls.mixed(root, "music-only", MUSIC_ONLY)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.workspace.cleanup()

    @classmethod
    def mixed(cls, root: Path, name: str, document: dict[str, Any]) -> Run:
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
        result = offline(
            image("ANIMONIO_APP_IMAGE"), root, "animonio", "mix", "--work", str(work), str(project)
        )
        if result.returncode != 0:
            raise AssertionError(result.stderr)
        reported = REPORT.fullmatch(result.stdout)
        if reported is None:
            raise AssertionError(result.stdout)
        return Run(work, laid, reported.groupdict())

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
