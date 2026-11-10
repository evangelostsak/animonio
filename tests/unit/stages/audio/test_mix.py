import json
import math
import tempfile
import unittest
from pathlib import Path
from typing import Any

from animonio.spec.models import Project
from animonio.stages.audio.ffmpeg import MixError
from animonio.stages.audio.graph import (
    ALONE,
    DUCKED,
    bed,
    conformed,
    first_pass,
    measuring,
    outside,
    second_pass,
    selecting,
    speech,
    voice_alone,
    voice_and_music,
    within,
)
from animonio.stages.audio.loudness import Loudness, Measured
from animonio.stages.audio.mix import Margins, Mixed, mix
from animonio.stages.timeline.layout import TimelineError
from tests.unit.stages.audio.fakes import BROKEN, Recorder
from tests.unit.stages.audio.fakes import first_pass as printed_first_pass

DISCARDED = ["-map", "[out]", "-f", "null", "-"]
SPEECH = Loudness(-22.2, -5.0)
MUSIC = Loudness(-8.5, -0.5)
FINAL = Loudness(-16.0, -1.5)
VOICE_LEVEL = Loudness(-23.0, -6.0)
UNDER = Loudness(-40.5, -20.0)
BETWEEN = Loudness(-37.0, -19.0)
SILENCE = Loudness(-70.0, -math.inf)
FOUND = Measured(
    input_i=-22.98, input_tp=-6.49, input_lra=2.4, input_thresh=-33.75, target_offset=0.26
)
LINES = {
    "id": "intro",
    "start": 0,
    "end": 354,
    "lines": [{"id": "l01", "start": 15, "end": 153}, {"id": "l02", "start": 164, "end": 345}],
}
OUTRO = {"id": "outro", "start": 354, "end": 414, "lines": []}
SPANS = ((0.5, 5.1), (164 / 30, 11.5))


def document(*, lines: bool = True, music: bool = True) -> dict[str, Any]:
    spoken = [
        {"id": "l01", "voice": "narrator", "text": "Hi."},
        {"id": "l02", "voice": "narrator", "text": "Bye."},
    ]
    return {
        "format": {"width": 64, "height": 48, "fps": 30},
        "voices": {"narrator": {"engine": "speech", "model": "kokoro", "voice": "af_heart"}},
        "assets": {"bed": "music/bed.mp3"},
        "music": {"asset": "bed", "gain": 0.25} if music else None,
        "scenes": [
            {"id": "intro", "lines": spoken if lines else [], "min_duration": 11.8},
            {"id": "outro", "min_duration": 2.0},
        ],
    }


class MixTest(unittest.TestCase):
    work: Path
    directory: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        self.work = self.directory / "build"
        (self.work / "takes").mkdir(parents=True)

    def lay_out(self, *, lines: bool = True) -> None:
        intro = LINES if lines else {**LINES, "lines": []}
        timeline = {"fps": 30, "frames": 414, "scenes": [intro, OUTRO]}
        (self.work / "timeline.json").write_text(json.dumps(timeline), encoding="utf-8")
        if lines:
            for line in ("l01", "l02"):
                (self.work / "takes" / f"{line}.wav").write_bytes(b"RIFF")

    def mix(self, recorder: Recorder, *, lines: bool = True, music: bool = True) -> Mixed:
        project = Project.model_validate(document(lines=lines, music=music))
        return mix(project, self.directory, self.work, recorder)

    def path(self, *parts: str) -> str:
        return str(self.work.joinpath(*parts))

    @property
    def takes(self) -> list[str]:
        return ["-i", self.path("takes", "l01.wav"), "-i", self.path("takes", "l02.wav")]

    @property
    def stems(self) -> list[str]:
        return ["-i", self.path("stems", "voice.wav"), "-i", self.path("stems", "music.wav")]

    def normalised(self, sources: list[str], mixed: str, found: Measured | None) -> list[list[str]]:
        targets = Project.model_validate(document()).loudness
        return [
            [*sources, "-filter_complex", first_pass(mixed, targets), *DISCARDED],
            [
                *sources,
                "-filter_complex",
                second_pass(mixed, targets, found, 662400),
                *("-map", "[out]", "-c:a", "pcm_s16le", self.path("mix.part.wav")),
            ],
            ["-i", self.path("mix.wav"), "-filter_complex", measuring(ALONE), *DISCARDED],
        ]

    def test_takes_and_music_become_stems_a_normalised_mix_and_voice_margins(self) -> None:
        self.lay_out()
        (self.work / "mix.wav").write_bytes(b"previous")
        recorder = Recorder([SPEECH, MUSIC, FINAL, VOICE_LEVEL, UNDER, BETWEEN])
        mixed = self.mix(recorder)
        self.assertEqual(mixed, Mixed(self.work / "mix.wav", 414, 30, FINAL, Margins(17.5, 14.0)))
        self.assertEqual((self.work / "mix.wav").read_bytes(), b"RIFF")
        self.assertFalse((self.work / "mix.part.wav").exists())
        voice = speech([24000, 262400], 662400)
        source = str(self.directory / "music" / "bed.mp3")
        music = bed("[2:a]", -26.5412)
        self.assertEqual(
            recorder.calls,
            [
                [*self.takes, "-filter_complex", measuring(voice), *DISCARDED],
                ["-i", source, "-filter_complex", measuring(conformed("[0:a]")), *DISCARDED],
                [
                    *self.takes,
                    *("-stream_loop", "-1", "-i", source),
                    "-filter_complex",
                    voice_and_music(voice, -0.8, music, 662400),
                    *("-map", "[voice]", "-c:a", "pcm_f32le", self.path("stems", "voice.wav")),
                    *("-map", "[music]", "-c:a", "pcm_f32le", self.path("stems", "music.wav")),
                ],
                *self.normalised(self.stems, DUCKED, FOUND),
                [
                    *("-i", self.path("stems", "voice.wav"), "-filter_complex"),
                    measuring(selecting(within(SPANS))),
                    *DISCARDED,
                ],
                [
                    *("-i", self.path("stems", "music.wav"), "-filter_complex"),
                    measuring(selecting(within(SPANS))),
                    *DISCARDED,
                ],
                [
                    *("-i", self.path("stems", "music.wav"), "-filter_complex"),
                    measuring(selecting(outside(SPANS))),
                    *DISCARDED,
                ],
            ],
        )

    def test_a_project_without_music_mixes_the_voice_alone(self) -> None:
        self.lay_out()
        recorder = Recorder([SPEECH, FINAL])
        mixed = self.mix(recorder, music=False)
        self.assertEqual(mixed, Mixed(self.work / "mix.wav", 414, 30, FINAL, None))
        voice = speech([24000, 262400], 662400)
        voice_only = ["-i", self.path("stems", "voice.wav")]
        self.assertEqual(
            recorder.calls,
            [
                [*self.takes, "-filter_complex", measuring(voice), *DISCARDED],
                [
                    *self.takes,
                    "-filter_complex",
                    voice_alone(voice, -0.8),
                    *("-map", "[voice]", "-c:a", "pcm_f32le", self.path("stems", "voice.wav")),
                ],
                *self.normalised(voice_only, ALONE, FOUND),
            ],
        )
        self.assertFalse((self.work / "stems" / "music.wav").exists())

    def test_a_project_without_lines_mixes_the_music_over_silence(self) -> None:
        self.lay_out(lines=False)
        recorder = Recorder([MUSIC, FINAL])
        mixed = self.mix(recorder, lines=False)
        self.assertEqual(mixed, Mixed(self.work / "mix.wav", 414, 30, FINAL, None))
        source = str(self.directory / "music" / "bed.mp3")
        self.assertEqual(
            recorder.calls[1],
            [
                *("-stream_loop", "-1", "-i", source, "-filter_complex"),
                voice_and_music(speech([], 662400), 0.0, bed("[0:a]", -26.5412), 662400),
                *("-map", "[voice]", "-c:a", "pcm_f32le", self.path("stems", "voice.wav")),
                *("-map", "[music]", "-c:a", "pcm_f32le", self.path("stems", "music.wav")),
            ],
        )
        self.assertEqual(len(recorder.calls), 5)

    def test_a_silent_project_is_kept_silent_and_reported_without_loudness(self) -> None:
        self.lay_out(lines=False)
        silent = printed_first_pass(input_i="-inf", input_tp="-inf", target_offset="inf")
        recorder = Recorder([SILENCE], first=silent)
        mixed = self.mix(recorder, lines=False, music=False)
        self.assertEqual(mixed, Mixed(self.work / "mix.wav", 414, 30, None, None))
        voice_only = ["-i", self.path("stems", "voice.wav")]
        self.assertEqual(recorder.calls[1:], self.normalised(voice_only, ALONE, None))
        self.assertEqual(
            recorder.calls[0][1],
            voice_alone("anullsrc=r=48000:cl=stereo,atrim=end_sample=662400", 0.0),
        )

    def test_unmeasurable_stems_keep_their_level_and_give_no_margins(self) -> None:
        self.lay_out()
        recorder = Recorder([SILENCE, SILENCE, FINAL, VOICE_LEVEL, SILENCE, SILENCE])
        self.assertEqual(self.mix(recorder).margins, Margins(None, None))
        music = bed("[2:a]", 0.0)
        self.assertEqual(
            recorder.calls[2][9],
            voice_and_music(speech([24000, 262400], 662400), 0.0, music, 662400),
        )
        recorder = Recorder([SPEECH, MUSIC, FINAL, SILENCE, UNDER, BETWEEN])
        self.assertEqual(self.mix(recorder).margins, Margins(None, None))

    def test_a_missing_take_is_named_before_ffmpeg_runs(self) -> None:
        self.lay_out()
        (self.work / "takes" / "l02.wav").unlink()
        recorder = Recorder([])
        with self.assertRaises(MixError) as raised:
            self.mix(recorder)
        take = self.work / "takes" / "l02.wav"
        self.assertEqual(
            str(raised.exception), f"line l02: no take at {take}; run animonio speak first"
        )
        self.assertEqual(recorder.calls, [])

    def test_a_missing_timeline_is_named(self) -> None:
        with self.assertRaises(TimelineError):
            self.mix(Recorder([]))

    def test_a_broken_music_file_is_named(self) -> None:
        self.lay_out()
        source = self.directory / "music" / "bed.mp3"
        with self.assertRaises(MixError) as raised:
            self.mix(Recorder([SPEECH], broken=str(source)))
        self.assertEqual(str(raised.exception), f"music {source}: {BROKEN}")
