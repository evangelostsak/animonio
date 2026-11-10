import math
import unittest

from animonio.stages.audio.ffmpeg import FFmpegError
from animonio.stages.audio.loudness import Loudness, Measured, measured, summary
from tests.unit.stages.audio.fakes import first_pass
from tests.unit.stages.audio.fakes import summary as printed


class SummaryTest(unittest.TestCase):
    def test_the_last_summary_gives_the_integrated_loudness_and_true_peak(self) -> None:
        stderr = printed(Loudness(-23.5, -9.9)) + printed(Loudness(-16.0, -1.5))
        self.assertEqual(summary(stderr), Loudness(-16.0, -1.5))

    def test_silence_has_no_true_peak(self) -> None:
        self.assertEqual(summary(printed(Loudness(-70.0, -math.inf))), Loudness(-70.0, -math.inf))

    def test_output_without_a_summary_is_refused(self) -> None:
        for stderr in ("", "Summary:\n  I: -16.0 LUFS\n", "  I: -16.0 LUFS\n  Peak: -1.5 dBFS\n"):
            with self.subTest(stderr=stderr), self.assertRaises(FFmpegError) as raised:
                summary(stderr)
            self.assertEqual(str(raised.exception), "ffmpeg printed no loudness summary")


class MeasurableTest(unittest.TestCase):
    def test_only_loudness_above_the_absolute_gate_is_measurable(self) -> None:
        self.assertTrue(Loudness(-69.9, -20.0).measurable)
        self.assertFalse(Loudness(-70.0, -20.0).measurable)


class MeasuredTest(unittest.TestCase):
    def test_the_last_measurement_gives_the_values_of_the_first_pass(self) -> None:
        stderr = first_pass(input_i="-30.00") + first_pass()
        self.assertEqual(
            measured(stderr),
            Measured(
                input_i=-22.98,
                input_tp=-6.49,
                input_lra=2.4,
                input_thresh=-33.75,
                target_offset=0.26,
            ),
        )

    def test_silence_measures_minus_infinity(self) -> None:
        found = measured(first_pass(input_i="-inf", input_tp="-inf", target_offset="inf"))
        self.assertEqual((found.input_i, found.target_offset), (-math.inf, math.inf))

    def test_output_without_a_measurement_is_refused(self) -> None:
        for stderr in ("", "{}", first_pass(input_i="loud"), "} {"):
            with self.subTest(stderr=stderr), self.assertRaises(FFmpegError) as raised:
                measured(stderr)
            self.assertEqual(str(raised.exception), "ffmpeg printed no loudness measurement")
