import json
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

from animonio.spec.models import Project
from animonio.stages.audio.effects import PEAK, SAMPLE, Strike, calls, play, strikes
from animonio.stages.audio.ffmpeg import FFmpegError
from animonio.stages.audio.sounds import MixError
from animonio.stages.timeline.layout import Layout, LineTime, SceneTime
from tests.unit.pipeline.documents import minimal

LAID = Layout(
    10,
    50,
    (SceneTime("yard", 0, 20, ()), SceneTime("walk", 20, 50, (LineTime("l01", 25, 35),))),
)
LINE = {"id": "l01", "voice": "narrator", "text": "Hi."}
STEPS = {"yard": [0.5, 1.0001], "walk": [2.0], "gone": [9.0]}
GRAPH = "[0:a]aresample=48000,aformat=channel_layouts=stereo[out]"


def project(yard: dict[str, Any], walk: dict[str, Any]) -> Project:
    document = minimal()
    document["assets"] = {"bark": "bark.wav", "step": "step.wav"}
    document["scenes"] = [
        {"id": "yard", "min_duration": 2} | yard,
        {"id": "walk", "lines": [LINE]} | walk,
    ]
    return Project.model_validate(document)


class WorkTest(unittest.TestCase):
    work: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.work = Path(workspace.name)

    def write_steps(self, value: object) -> None:
        (self.work / "steps.json").write_text(json.dumps(value), encoding="utf-8")


class StrikesTest(WorkTest):
    def found(self, yard: dict[str, Any], walk: dict[str, Any]) -> list[Strike]:
        return strikes(project(yard, walk), LAID, self.work)

    def failure(self, yard: dict[str, Any], walk: dict[str, Any]) -> str:
        with self.assertRaises(MixError) as raised:
            self.found(yard, walk)
        return str(raised.exception)

    def test_a_sound_counts_from_the_start_of_its_scene_or_line(self) -> None:
        sounds = [
            {"asset": "bark"},
            {"asset": "bark", "after": 0.25, "gain": 1},
            {"asset": "step", "line": "l01"},
            {"asset": "step", "line": "l01", "after": 1.5},
        ]
        self.assertEqual(
            self.found({}, {"sounds": sounds}),
            [
                Strike("bark", 0.5, 96000),
                Strike("bark", 1, 108000),
                Strike("step", 0.5, 120000),
                Strike("step", 0.5, 192000),
            ],
        )

    def test_the_footsteps_of_a_scene_are_heard_when_the_composition_says(self) -> None:
        self.write_steps(STEPS)
        steps, louder = {"asset": "step"}, {"asset": "bark", "gain": 0.5}
        self.assertEqual(
            self.found({"footsteps": steps}, {"footsteps": louder, "sounds": [{"asset": "step"}]}),
            [
                Strike("step", 0.25, 24000),
                Strike("step", 0.25, 48005),
                Strike("bark", 0.5, 96000),
                Strike("step", 0.5, 96000),
            ],
        )
        self.assertEqual(self.found({}, {"footsteps": steps}), [Strike("step", 0.25, 96000)])

    def test_a_sound_after_the_end_of_its_scene_is_named(self) -> None:
        late = {"asset": "bark", "line": "l01", "after": 3.75}
        self.assertEqual(
            self.failure({}, {"sounds": [{"asset": "bark"}, late]}),
            "scenes[1].sounds[1].after: starts 1.25 s after the scene has ended",
        )
        self.assertEqual(
            self.failure({"sounds": [{"asset": "bark", "after": 2}]}, {}),
            "scenes[0].sounds[0].after: starts 0.00 s after the scene has ended",
        )

    def test_missing_footsteps_ask_for_the_composition(self) -> None:
        path, steps = self.work / "steps.json", {"footsteps": {"asset": "step"}}
        self.assertEqual(
            self.failure(steps, {}), f"no footsteps at {path}; run animonio compose first"
        )
        message = f"{path} lacks the footsteps of a scene; run animonio compose again"
        broken: list[object] = [{"walk": [1.0]}, [], {"yard": ["soon"]}]
        for value in broken:
            with self.subTest(value=value):
                self.write_steps(value)
                self.assertEqual(self.failure(steps, {}), message)


class CallsTest(WorkTest):
    BARKS = project(
        {"elements": [{"type": "character", "character": "rex", "acts": [{"sound": "bark"}]}]}, {}
    )

    def write_calls(self, value: object) -> None:
        (self.work / "calls.json").write_text(json.dumps(value), encoding="utf-8")

    def failure(self) -> str:
        with self.assertRaises(MixError) as raised:
            calls(self.BARKS, self.work)
        return str(raised.exception)

    def test_the_sounds_of_the_characters_are_heard_when_the_composition_says(self) -> None:
        bark, howl = ({"at": at, "file": f"calls/{at}.wav"} for at in (0.5, 1.0001))
        self.write_calls({"walk": [howl], "yard": [bark, bark], "gone": [bark]})
        self.assertEqual(
            calls(self.BARKS, self.work),
            [
                Strike("calls/0.5.wav", 1, 24000),
                Strike("calls/0.5.wav", 1, 24000),
                Strike("calls/1.0001.wav", 1, 48005),
            ],
        )

    def test_a_project_in_which_nobody_makes_a_sound_needs_no_file(self) -> None:
        self.assertEqual(calls(project({}, {}), self.work), [])

    def test_missing_sounds_ask_for_the_composition(self) -> None:
        path = self.work / "calls.json"
        self.assertEqual(
            self.failure(), f"no character sounds at {path}; run animonio compose first"
        )
        message = f"{path} lacks the character sounds of a scene; run animonio compose again"
        broken: list[object] = [{"yard": []}, {"yard": [], "walk": [{"at": 1}]}]
        for value in broken:
            with self.subTest(value=value):
                self.write_calls(value)
                self.assertEqual(self.failure(), message)


class Decoder:
    def __init__(self, sounds: dict[str, list[tuple[float, float]]]) -> None:
        """Args:
        sounds: the samples of every sound by the name of its file; any other cannot be read.
        """
        self.sounds = sounds
        self.calls: list[list[str]] = []
        self.track: np.ndarray[Any, np.dtype[np.float32]] = np.zeros((0, 2), SAMPLE)

    def __call__(self, arguments: Sequence[str]) -> str:
        self.calls.append(list(arguments))
        source = Path(arguments[arguments.index("-i") + 1])
        if source.suffix == ".raw":
            self.track = np.fromfile(source, SAMPLE).reshape(-1, 2)
            return ""
        if source.name not in self.sounds:
            message = "Invalid data"
            raise FFmpegError(message)
        np.array(self.sounds[source.name], SAMPLE).tofile(arguments[-1])
        return ""


class PlayTest(WorkTest):
    def played(self, decoder: Decoder, placed: list[Strike], length: int) -> list[list[float]]:
        sources = {name: Path(f"{name}.wav") for name in ("bark", "step", "unheard")}
        play(placed, sources, length, self.work / "effects.wav", decoder)
        return [[round(value / PEAK, 5) for value in pair] for pair in decoder.track.tolist()]

    def test_every_sound_is_decoded_once_levelled_by_its_peak_and_added_where_it_starts(
        self,
    ) -> None:
        decoder = Decoder({"bark.wav": [(0.1, -0.2), (0.05, 0)], "step.wav": [(0.5, 0.25)]})
        placed = [Strike("step", 0.5, 1), Strike("bark", 1, 0), Strike("step", 0.25, 3)]
        self.assertEqual(
            self.played(decoder, placed, 5),
            [[0.5, -1.0], [0.75, 0.25], [0, 0], [0.25, 0.125], [0, 0]],
        )
        raw, stem = str(self.work / "effects.raw"), str(self.work / "effects.wav")
        decode = ["-filter_complex", GRAPH, "-map", "[out]", "-f", "f32le", "-c:a", "pcm_f32le"]
        self.assertEqual(
            decoder.calls,
            [
                ["-i", "bark.wav", *decode, raw],
                ["-i", "step.wav", *decode, raw],
                [
                    *("-f", "f32le", "-ar", "48000", "-ac", "2"),
                    "-i",
                    raw,
                    "-c:a",
                    "pcm_f32le",
                    stem,
                ],
            ],
        )
        self.assertEqual(list(self.work.iterdir()), [])

    def test_the_loudest_sample_lies_nine_decibels_below_full_scale(self) -> None:
        decoder = Decoder({"bark.wav": [(0.1, -0.2)]})
        self.played(decoder, [Strike("bark", 1, 0)], 1)
        self.assertAlmostEqual(float(20 * np.log10(-decoder.track.min())), -9, places=5)

    def test_a_sound_is_cut_at_the_end_of_the_video(self) -> None:
        decoder = Decoder({"bark.wav": [(1, 1), (0.5, 0.5), (0.25, 0.25)]})
        placed = [Strike("bark", 1, 1), Strike("bark", 1, 3), Strike("bark", 1, 4)]
        self.assertEqual(self.played(decoder, placed, 3), [[0, 0], [1, 1], [0.5, 0.5]])

    def test_a_silent_or_empty_sound_stays_silent(self) -> None:
        decoder = Decoder({"bark.wav": [(0, 0)], "step.wav": []})
        placed = [Strike("bark", 1, 0), Strike("step", 1, 0)]
        self.assertEqual(self.played(decoder, placed, 2), [[0, 0], [0, 0]])

    def test_a_scene_where_nobody_walks_is_silent(self) -> None:
        decoder = Decoder({})
        self.assertEqual(self.played(decoder, [], 2), [[0, 0], [0, 0]])
        self.assertEqual(len(decoder.calls), 1)

    def test_a_sound_that_ffmpeg_cannot_decode_is_named(self) -> None:
        with self.assertRaises(MixError) as raised:
            self.played(Decoder({}), [Strike("bark", 1, 0)], 2)
        self.assertEqual(str(raised.exception), "sound bark.wav: Invalid data")
