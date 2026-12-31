import json
import math
import tempfile
import unittest
from pathlib import Path
from typing import Any

from animonio.spec.models import Project
from animonio.stages.audio import ambience
from animonio.stages.audio.graph import (
    ALONE,
    bed,
    conformed,
    ducked,
    limited,
    measuring,
    mono,
    outside,
    repeated,
    selecting,
    speech,
    summed,
    voice_alone,
    within,
)
from animonio.stages.audio.loudness import Loudness
from animonio.stages.audio.mix import Margins, Mixed, mix
from animonio.stages.audio.sounds import MixError
from animonio.stages.timeline.layout import TimelineError, read
from tests.unit.stages.audio.fakes import BROKEN, Recorder

DISCARDED = ["-map", "[out]", "-f", "null", "-"]
TAKES = (Loudness(-20.0, -2.0), Loudness(-26.5, -9.0))
SPEECH = Loudness(-22.2, -5.0)
MUSIC = Loudness(-8.5, -0.5)
FINAL = Loudness(-16.0, -1.5)
VOICE_LEVEL = Loudness(-23.0, -6.0)
UNDER = Loudness(-40.5, -20.0)
BETWEEN = Loudness(-37.0, -19.0)
SILENCE = Loudness(-70.0, -math.inf)
SUM = Loudness(-22.8, -8.3)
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
        "assets": {
            "bed": "music/bed.mp3",
            "bark": "bark.wav",
            "forest": "forest.ogg",
            "river": "river.ogg",
        },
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
        self.lay_out_scenes(LINES if lines else {**LINES, "lines": []}, OUTRO)
        if lines:
            for line in ("l01", "l02"):
                (self.work / "takes" / f"{line}.wav").write_bytes(b"RIFF")

    def lay_out_scenes(self, *scenes: dict[str, Any]) -> None:
        timeline = {"fps": 30, "frames": 414, "scenes": list(scenes)}
        (self.work / "timeline.json").write_text(json.dumps(timeline), encoding="utf-8")

    def mix(self, recorder: Recorder, *, lines: bool = True, music: bool = True) -> Mixed:
        project = Project.model_validate(document(lines=lines, music=music))
        return mix(project, self.directory, self.work, recorder)

    def path(self, *parts: str) -> str:
        return str(self.work.joinpath(*parts))

    @property
    def takes(self) -> list[str]:
        return ["-i", self.path("takes", "l01.wav"), "-i", self.path("takes", "l02.wav")]

    @property
    def measured(self) -> list[list[str]]:
        """Returns the runs that measure how loud every take is."""
        chain = measuring(repeated(mono("[0:a]")))
        return [
            ["-i", self.path("takes", f"{line}.wav"), "-filter_complex", chain, *DISCARDED]
            for line in ("l01", "l02")
        ]

    def stems(self, *names: str) -> list[str]:
        return [part for name in names for part in ("-i", self.path("stems", f"{name}.wav"))]

    def spoken(self, sources: list[str], voice: str, level: float) -> list[str]:
        stem = self.path("stems", "voice.wav")
        chain = voice_alone(voice, level)
        return [
            *(*sources, "-filter_complex", chain),
            *("-map", "[voice]", "-c:a", "pcm_f32le", stem),
        ]

    def looped(self, files: list[str], under: str, name: str) -> list[str]:
        """Returns the run that ducks sounds which loop under the voice into a stem."""
        sources = [part for file in files for part in ("-i", str(self.directory / file))]
        return [
            *(*self.stems("voice"), *sources, "-filter_complex", ducked(under, 662400)),
            *("-map", "[out]", "-c:a", "pcm_f32le", self.path("stems", f"{name}.wav")),
        ]

    def normalised(self, sources: list[str], mixed: str, *levels: float) -> list[list[str]]:
        """Returns the runs that measure the sum and write and measure the mix at every level."""
        partial = self.path("mix.part.wav")
        runs = [[*sources, "-filter_complex", measuring(mixed), *DISCARDED]]
        for level in levels:
            chain = limited(mixed, level, -1.5, 662400)
            written = ("-map", "[out]", "-c:a", "pcm_s16le", partial)
            runs += [
                [*sources, "-filter_complex", chain, *written],
                ["-i", partial, "-filter_complex", measuring(ALONE), *DISCARDED],
            ]
        return runs

    def test_takes_and_music_become_stems_a_normalised_mix_and_voice_margins(self) -> None:
        self.lay_out()
        (self.work / "mix.wav").write_bytes(b"previous")
        recorder = Recorder([*TAKES, SPEECH, MUSIC, SUM, FINAL, VOICE_LEVEL, UNDER, BETWEEN])
        mixed = self.mix(recorder)
        self.assertEqual(mixed, Mixed(self.work / "mix.wav", 414, 30, FINAL, Margins(17.5, 14.0)))
        self.assertEqual((self.work / "mix.wav").read_bytes(), b"RIFF")
        self.assertFalse((self.work / "mix.part.wav").exists())
        voice = speech([(24000, -3.0), (262400, 3.5)], 662400)
        source = str(self.directory / "music" / "bed.mp3")
        self.assertEqual(
            recorder.calls,
            [
                *self.measured,
                [*self.takes, "-filter_complex", measuring(voice), *DISCARDED],
                self.spoken(self.takes, voice, -0.8),
                ["-i", source, "-filter_complex", measuring(conformed("[0:a]")), *DISCARDED],
                self.looped(["music/bed.mp3"], bed("[1:a]", -26.5412, 662400), "music"),
                *self.normalised(self.stems("voice", "music"), summed(2), 6.8),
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
        recorder = Recorder([*TAKES, SPEECH, SUM, FINAL])
        mixed = self.mix(recorder, music=False)
        self.assertEqual(mixed, Mixed(self.work / "mix.wav", 414, 30, FINAL, None))
        voice = speech([(24000, -3.0), (262400, 3.5)], 662400)
        self.assertEqual(
            recorder.calls,
            [
                *self.measured,
                [*self.takes, "-filter_complex", measuring(voice), *DISCARDED],
                self.spoken(self.takes, voice, -0.8),
                *self.normalised(self.stems("voice"), ALONE, 6.8),
            ],
        )
        self.assertEqual([path.name for path in (self.work / "stems").iterdir()], ["voice.wav"])

    def test_the_gain_changes_until_the_limited_mix_is_close_to_its_target(self) -> None:
        self.lay_out()
        for found, levels in (
            ((-16.7, -16.3, -16.1), (6.8, 7.5, 7.8)),
            ((-15.7, -15.9), (6.8, 6.5)),
            ((-16.5,) * 8, tuple(6.8 + index / 2 for index in range(8))),
        ):
            with self.subTest(found=found):
                measured = [Loudness(integrated, -1.7) for integrated in found]
                recorder = Recorder([*TAKES, SPEECH, SUM, *measured])
                self.assertEqual(self.mix(recorder, music=False).loudness, measured[-1])
                runs = self.normalised(self.stems("voice"), ALONE, *levels)
                self.assertEqual(recorder.calls[4:], runs)

    def test_a_mix_an_eighth_of_a_unit_off_is_not_close_yet(self) -> None:
        self.lay_out()
        value = {**document(music=False), "loudness": {"integrated_lufs": -16.125}}
        recorder = Recorder([*TAKES, SPEECH, SUM, FINAL, FINAL, Loudness(-16.1, -1.5)])
        mixed = mix(Project.model_validate(value), self.directory, self.work, recorder)
        self.assertEqual(mixed.loudness, Loudness(-16.1, -1.5))

    def test_ambiences_loop_under_the_voice_and_effects_are_added_unducked(self) -> None:
        self.lay_out()
        value = document()
        forest = {"asset": "forest", "gain": 0.25}
        sounds = [{"asset": "bark"}, {"asset": "bark", "after": 1}]
        value["scenes"][0] |= {"ambience": forest, "sounds": sounds}
        value["scenes"][1]["ambience"] = {"asset": "river", "gain": 0.5}
        value["scenes"].append({"id": "end", "min_duration": 1, "ambience": forest})
        self.lay_out_scenes(LINES, {**OUTRO, "end": 384}, {**OUTRO, "id": "end", "start": 384})
        project = Project.model_validate(value)
        river, trees = Loudness(-20.0, -3.0), Loudness(-30.0, -9.0)
        margins = (VOICE_LEVEL, UNDER, BETWEEN)
        recorder = Recorder([*TAKES, SPEECH, MUSIC, trees, river, SUM, FINAL, *margins])
        mixed = mix(project, self.directory, self.work, recorder)
        self.assertEqual(mixed.margins, Margins(17.5, 14.0))
        self.assertEqual(
            [call[1] for call in recorder.calls[6:8]],
            [str(self.directory / "forest.ogg"), str(self.directory / "river.ogg")],
        )
        beds = ambience.beds(project, read(project, self.work))
        levels = (-5.0412, -9.0206, -5.0412)
        chains = [
            ambience.chain(f"[{index}:a]", level, one)
            for index, level, one in zip((1, 2, 3), levels, beds, strict=True)
        ]
        self.assertEqual(
            recorder.calls[8],
            self.looped(
                ["forest.ogg", "river.ogg", "forest.ogg"],
                ambience.layered(chains, 662400),
                "ambience",
            ),
        )
        raw = self.path("stems", "effects.raw")
        self.assertEqual([call[-1] for call in recorder.calls[9:10]], [raw])
        self.assertEqual(recorder.calls[9][:2], ["-i", str(self.directory / "bark.wav")])
        self.assertEqual(recorder.calls[10][-1], self.path("stems", "effects.wav"))
        everything = self.stems("voice", "music", "ambience", "effects")
        self.assertEqual(recorder.calls[11:14], self.normalised(everything, summed(4), 6.8))

    def test_the_sounds_of_the_characters_are_effects_from_the_work_directory(self) -> None:
        self.lay_out()
        value = document(music=False)
        dog = {"type": "character", "character": "rex", "acts": [{"sound": "bark"}]}
        value["scenes"][0]["elements"] = [dog]
        call = {"at": 0.5, "file": "calls/rex/bark.wav"}
        first, *others = (scene["id"] for scene in value["scenes"])
        found = {first: [call], **{scene: [] for scene in others}}
        (self.work / "calls.json").write_text(json.dumps(found), encoding="utf-8")
        recorder = Recorder([*TAKES, SPEECH, SUM, FINAL, FINAL])
        mix(Project.model_validate(value), self.directory, self.work, recorder)
        self.assertIn(
            ["-i", self.path("calls", "rex", "bark.wav"), self.path("stems", "effects.raw")],
            [[*call[:2], call[-1]] for call in recorder.calls],
        )
        self.assertIn(self.path("stems", "effects.wav"), [call[-1] for call in recorder.calls])

    def test_a_broken_ambience_is_named(self) -> None:
        self.lay_out()
        value = document(music=False)
        value["scenes"][1]["ambience"] = {"asset": "river"}
        source = self.directory / "river.ogg"
        recorder = Recorder([*TAKES, SPEECH], broken=str(source))
        with self.assertRaises(MixError) as raised:
            mix(Project.model_validate(value), self.directory, self.work, recorder)
        self.assertEqual(str(raised.exception), f"ambience {source}: {BROKEN}")

    def test_a_project_without_lines_mixes_the_music_over_silence(self) -> None:
        self.lay_out(lines=False)
        recorder = Recorder([MUSIC, SUM, FINAL])
        mixed = self.mix(recorder, lines=False)
        self.assertEqual(mixed, Mixed(self.work / "mix.wav", 414, 30, FINAL, None))
        self.assertEqual(recorder.calls[0], self.spoken([], speech([], 662400), 0.0))
        under = bed("[1:a]", -26.5412, 662400)
        self.assertEqual(recorder.calls[2], self.looped(["music/bed.mp3"], under, "music"))
        self.assertEqual(len(recorder.calls), 6)

    def test_a_silent_project_is_kept_silent_and_reported_without_loudness(self) -> None:
        self.lay_out(lines=False)
        recorder = Recorder([SILENCE, SILENCE])
        mixed = self.mix(recorder, lines=False, music=False)
        self.assertEqual(mixed, Mixed(self.work / "mix.wav", 414, 30, None, None))
        self.assertEqual(recorder.calls[1:], self.normalised(self.stems("voice"), ALONE, 0.0))
        self.assertEqual(
            recorder.calls[0][1],
            voice_alone("anullsrc=r=48000:cl=stereo,atrim=end_sample=662400", 0.0),
        )

    def test_unmeasurable_stems_keep_their_level_and_give_no_margins(self) -> None:
        self.lay_out()
        levels = [SILENCE] * 4
        recorder = Recorder([*levels, SUM, FINAL, VOICE_LEVEL, SILENCE, SILENCE])
        self.assertEqual(self.mix(recorder).margins, Margins(None, None))
        voice = speech([(24000, 0.0), (262400, 0.0)], 662400)
        self.assertEqual(recorder.calls[3], self.spoken(self.takes, voice, 0.0))
        under = bed("[1:a]", 0.0, 662400)
        self.assertEqual(recorder.calls[5], self.looped(["music/bed.mp3"], under, "music"))
        recorder = Recorder([*TAKES, SPEECH, MUSIC, SUM, FINAL, SILENCE, UNDER, BETWEEN])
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
            self.mix(Recorder([*TAKES, SPEECH], broken=str(source)))
        self.assertEqual(str(raised.exception), f"music {source}: {BROKEN}")
