import math
import tempfile
import unittest
from pathlib import Path

from animonio.stages.audio.graph import measuring, mono, repeated
from animonio.stages.audio.loudness import Loudness
from animonio.stages.speech import audio
from animonio.stages.speech.audio import AudioError
from animonio.stages.speech.recorded import read
from tests.unit.stages.speech.fakes import Converter

SAMPLES = (0, 900, -900)
RECORDING = Path("recordings/intro-2.m4a")


class ReadTest(unittest.TestCase):
    def read(self, loudness: Loudness) -> tuple[audio.Audio, list[list[str]], str]:
        ffmpeg = Converter(loudness, SAMPLES)
        with tempfile.TemporaryDirectory() as directory:
            converted = Path(directory) / "intro-2.wav"
            found = read(ffmpeg, RECORDING, converted)
        return found, ffmpeg.calls, str(converted)

    def test_a_recording_is_measured_and_becomes_a_mono_wav_as_loud_as_the_other_takes(
        self,
    ) -> None:
        found, calls, converted = self.read(Loudness(-35.5, -20.0))
        self.assertEqual(found, audio.Audio(48000, SAMPLES))
        chain = measuring(repeated(mono("[0:a]")))
        self.assertEqual(
            calls,
            [
                [
                    *("-i", str(RECORDING), "-filter_complex", chain),
                    *("-map", "[out]", "-f", "null", "-"),
                ],
                [
                    *("-i", str(RECORDING), "-filter_complex"),
                    "[0:a]aresample=48000,aformat=channel_layouts=mono,volume=12.50dB[out]",
                    *("-map", "[out]", "-c:a", "pcm_s16le", converted),
                ],
            ],
        )

    def test_a_recording_gets_no_louder_than_its_peaks_allow(self) -> None:
        _, calls, _ = self.read(Loudness(-35.5, -4.0))
        self.assertTrue(calls[1][3].endswith(",volume=3.00dB[out]"), calls[1][3])

    def test_a_loud_recording_gets_quieter(self) -> None:
        _, calls, _ = self.read(Loudness(-12.0, 0.0))
        self.assertTrue(calls[1][3].endswith(",volume=-11.00dB[out]"), calls[1][3])

    def test_a_silent_recording_is_refused_before_it_is_converted(self) -> None:
        with self.assertRaises(AudioError) as raised:
            self.read(Loudness(-70.0, -math.inf))
        self.assertEqual(str(raised.exception), "holds no sound that is loud enough to measure")
