import math
import unittest
from pathlib import Path

from animonio.stages.audio.level import gain, inputs, measure, voice
from animonio.stages.audio.loudness import EBUR128, Loudness
from tests.unit.stages.audio.fakes import Recorder

HEARD = Loudness(-20.5, -3.0)


class LevelTest(unittest.TestCase):
    def test_every_file_becomes_an_input(self) -> None:
        self.assertEqual(inputs(Path("a.wav"), Path("b.wav")), ["-i", "a.wav", "-i", "b.wav"])
        self.assertEqual(inputs(), [])

    def test_a_sound_is_measured_and_thrown_away(self) -> None:
        recorder = Recorder([HEARD])
        self.assertEqual(measure(recorder, ["-i", "a.wav"], "[0:a]anull"), HEARD)
        chain = f"[0:a]anull,{EBUR128}[out]"
        self.assertEqual(
            recorder.calls,
            [["-i", "a.wav", "-filter_complex", chain, "-map", "[out]", "-f", "null", "-"]],
        )

    def test_a_voice_is_measured_in_mono_and_long_enough_for_a_single_word(self) -> None:
        recorder = Recorder([HEARD])
        self.assertEqual(voice(recorder, Path("no.wav")), HEARD)
        self.assertEqual(
            recorder.calls[0][3],
            "[0:a]aresample=48000,aformat=channel_layouts=mono,"
            f"aloop=loop=9:size=2147483647,{EBUR128}[out]",
        )

    def test_the_gain_leads_to_the_level_and_leaves_silence_alone(self) -> None:
        self.assertEqual(gain(-23.0, HEARD), -2.5)
        self.assertEqual(gain(-23.0, Loudness(-70.0, -math.inf)), 0.0)
