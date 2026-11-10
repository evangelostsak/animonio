import unittest
from typing import Any

from hypothesis import assume, given
from hypothesis import strategies as st
from pydantic import TypeAdapter

from animonio.spec.models import Project
from animonio.stages.audio.loudness import Loudness
from animonio.stages.qa.checks import (
    Findings,
    detecting,
    identical,
    loudness,
    remove,
    sampled,
    silences,
    speech,
    streams,
)
from animonio.stages.qa.probe import Probed
from animonio.stages.timeline.layout import Layout
from tests.unit.stages.compose.studio import TIMELINE, document
from tests.unit.stages.qa.fakes import audio, described, video
from tests.unit.stages.qa.fakes import silences as printed

LAID = TypeAdapter(Layout).validate_python(TIMELINE)
SPOKEN = "speech: {} stretches without it longer than 1.2 s outside scenes without lines"
TIMES = st.floats(min_value=0, max_value=100, allow_nan=False)


def project(**fields: Any) -> Project:
    return Project.model_validate({**document(), **fields})


def probed(*found: dict[str, Any]) -> Probed:
    return Probed.model_validate_json(described(*found))


class FindingsTest(unittest.TestCase):
    def test_findings_add_up_kind_by_kind(self) -> None:
        self.assertEqual(
            Findings(("a",), ("b",), ("c",)) + Findings(("d",), ("e",), ("f",)),
            Findings(("a", "d"), ("b", "e"), ("c", "f")),
        )


class StreamsTest(unittest.TestCase):
    def test_a_video_of_the_project_and_its_timeline_passes(self) -> None:
        self.assertEqual(
            streams(probed(video(), audio()), project(), LAID),
            Findings(
                ("video h264 64x48 at 10/1 fps, 80 frames, 8.000 s", "audio aac, 8.021 s"), (), ()
            ),
        )

    def test_every_codec_size_rate_and_count_mismatch_fails(self) -> None:
        found = probed(
            video(codec_name="hevc", width=62, height=40, r_frame_rate="25/1", nb_read_packets=79),
            audio(codec_name="mp3"),
        )
        self.assertEqual(
            streams(found, project(), LAID).failures,
            (
                "video codec hevc, expected h264",
                "video size 62x40, expected 64x48",
                "frame rate 25/1, expected 10/1",
                "79 frames, but the timeline has 80",
                "audio codec mp3, expected aac",
            ),
        )

    def test_a_missing_or_doubled_stream_fails(self) -> None:
        self.assertEqual(
            streams(probed(audio()), project(), LAID),
            Findings(("audio aac, 8.021 s",), (), ("0 video streams, expected 1",)),
        )
        doubled = streams(probed(video(), audio(), audio()), project(), LAID)
        self.assertEqual(doubled.failures, ("2 audio streams, expected 1",))
        self.assertEqual(doubled.measured, ("video h264 64x48 at 10/1 fps, 80 frames, 8.000 s",))

    def test_audio_and_video_may_be_one_frame_apart(self) -> None:
        eight = project(format={"width": 64, "height": 48, "fps": 8})
        laid = TypeAdapter(Layout).validate_python({**TIMELINE, "fps": 8})
        frame = {"r_frame_rate": "8/1", "duration": 10.0}
        self.assertEqual(
            streams(probed(video(**frame), audio(duration=10.125)), eight, laid).failures, ()
        )
        self.assertEqual(
            streams(probed(video(**frame), audio(duration=9.75)), eight, laid).failures,
            ("audio lasts 9.750 s and video 10.000 s, more than one frame apart",),
        )


class LoudnessTest(unittest.TestCase):
    def test_loudness_within_its_tolerances_passes(self) -> None:
        checked = project(
            loudness={"integrated_lufs": -16.0, "true_peak_dbtp": -1.5},
            verification={"integrated_tolerance": 1.0, "true_peak_tolerance": 0.5},
        )
        line = (
            "loudness -17.0 LUFS, true peak -1.0 dBTP; target -16.0 LUFS within 1 LU, "
            "ceiling -1.5 dBTP plus 0.5 dB"
        )
        self.assertEqual(loudness(Loudness(-17.0, -1.0), checked), Findings((line,), (), ()))
        self.assertEqual(loudness(Loudness(-15.0, -3.0), checked).failures, ())

    def test_loudness_beyond_its_tolerances_fails(self) -> None:
        checked = project(
            loudness={"integrated_lufs": -20.0, "true_peak_dbtp": -3.0},
            verification={"integrated_tolerance": 0.5, "true_peak_tolerance": 0.25},
        )
        self.assertEqual(
            loudness(Loudness(-19.4, -2.7), checked).failures,
            (
                "integrated loudness -19.4 LUFS misses -20.0 LUFS by more than 0.5 LU",
                "true peak -2.7 dBTP rises above -3.0 dBTP by more than 0.25 dB",
            ),
        )
        self.assertEqual(len(loudness(Loudness(-20.6, -4.0), checked).failures), 1)


class SilencesTest(unittest.TestCase):
    def test_silences_come_from_the_ends_and_lengths_ffmpeg_prints(self) -> None:
        stderr = "Input #0, wav\n" + printed((0.0, 1.5), (4.25, 7.0))
        self.assertEqual(silences(stderr), [(0.0, 1.5), (4.25, 7.0)])
        self.assertEqual(silences("silence_start: 3\n"), [])

    def test_the_detector_finds_silences_as_long_as_the_warning(self) -> None:
        self.assertEqual(
            detecting(-50.0, 1.2), "[0:a]silencedetect=noise=-50.0dB:duration=1.2[out]"
        )


class RemoveTest(unittest.TestCase):
    def test_excluded_spans_are_cut_out(self) -> None:
        self.assertEqual(
            remove((1.0, 9.0), [(2.0, 3.0), (5.0, 6.0)]), [(1.0, 2.0), (3.0, 5.0), (6.0, 9.0)]
        )
        self.assertEqual(remove((1.0, 9.0), [(0.0, 10.0)]), [])
        self.assertEqual(remove((1.0, 9.0), [(9.0, 10.0), (0.0, 1.0)]), [(1.0, 9.0)])
        self.assertEqual(remove((1.0, 9.0), []), [(1.0, 9.0)])

    @given(TIMES, TIMES, st.lists(st.tuples(TIMES, TIMES), max_size=5))
    def test_pieces_lie_inside_the_span_and_outside_every_exclusion(
        self, first: float, second: float, excluded: list[tuple[float, float]]
    ) -> None:
        assume(first != second)
        span = (min(first, second), max(first, second))
        cuts = [(min(low, high), max(low, high)) for low, high in excluded]
        pieces = remove(span, cuts)
        for start, end in pieces:
            self.assertLess(start, end)
            self.assertGreaterEqual(start, span[0])
            self.assertLessEqual(end, span[1])
            for low, high in cuts:
                self.assertTrue(end <= low or start >= high)
        self.assertEqual(pieces, sorted(pieces))


class SpeechTest(unittest.TestCase):
    def check(self, *spans: tuple[float, float]) -> Findings:
        return speech(spans, LAID, project().verification)

    def test_stretches_up_to_the_warning_pass(self) -> None:
        self.assertEqual(self.check((0.0, 1.2)), Findings((SPOKEN.format(0),), (), ()))

    def test_stretches_up_to_the_failure_warn(self) -> None:
        self.assertEqual(
            self.check((0.5, 1.75), (2.5, 5.0)),
            Findings(
                (SPOKEN.format(2),),
                (
                    "no speech from 0.50 s to 1.75 s, 1.25 s, longer than 1.2 s",
                    "no speech from 2.50 s to 5.00 s, 2.50 s, longer than 1.2 s",
                ),
                (),
            ),
        )

    def test_longer_stretches_fail(self) -> None:
        self.assertEqual(
            self.check((2.5, 5.25)),
            Findings(
                (SPOKEN.format(1),),
                (),
                ("no speech from 2.50 s to 5.25 s, 2.75 s, longer than 2.5 s",),
            ),
        )

    def test_scenes_without_lines_are_excepted(self) -> None:
        self.assertEqual(
            self.check((4.5, 8.0)),
            Findings(
                (SPOKEN.format(1),),
                ("no speech from 4.50 s to 6.00 s, 1.50 s, longer than 1.2 s",),
                (),
            ),
        )
        self.assertEqual(self.check((5.0, 8.0)), Findings((SPOKEN.format(0),), (), ()))

    def test_speech_after_a_scene_without_lines_counts_again(self) -> None:
        scenes = [
            {"id": "intro", "start": 0, "end": 20, "lines": [{"id": "l1", "start": 2, "end": 15}]},
            {"id": "break", "start": 20, "end": 40, "lines": []},
            {
                "id": "outro",
                "start": 40,
                "end": 80,
                "lines": [{"id": "l2", "start": 60, "end": 75}],
            },
        ]
        laid = TypeAdapter(Layout).validate_python({"fps": 10, "frames": 80, "scenes": scenes})
        self.assertEqual(
            speech([(1.5, 6.0)], laid, project().verification).warnings,
            ("no speech from 4.00 s to 6.00 s, 2.00 s, longer than 1.2 s",),
        )


class SampledTest(unittest.TestCase):
    def test_five_frames_from_the_first_to_the_last_are_sampled(self) -> None:
        self.assertEqual(sampled(LAID), [0.0, 2.0, 4.0, 5.9, 7.9])

    def test_short_timelines_sample_each_frame_once(self) -> None:
        for frames, expected in ((1, [0.0]), (3, [0.0, 0.1, 0.2])):
            with self.subTest(frames=frames):
                laid = TypeAdapter(Layout).validate_python({**TIMELINE, "frames": frames})
                self.assertEqual(sampled(laid), expected)


class IdenticalTest(unittest.TestCase):
    TIMES = (0.0, 2.0, 7.9)
    LINE = "determinism: 3 sampled frames compared after seeking forward and backward"

    def test_frames_that_match_whatever_the_seek_order_pass(self) -> None:
        frames = (b"a", b"b", b"c")
        self.assertEqual(identical(self.TIMES, frames, frames), Findings((self.LINE,), (), ()))

    def test_every_differing_frame_fails(self) -> None:
        self.assertEqual(
            identical(self.TIMES, (b"a", b"b", b"c"), (b"a", b"x", b"y")).failures,
            (
                "the frame at 2.000 s differs between seeking forward and backward",
                "the frame at 7.900 s differs between seeking forward and backward",
            ),
        )
