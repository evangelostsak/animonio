import io
import itertools
import struct
import unittest
import wave

from hypothesis import given
from hypothesis import strategies as st

from animonio.stages.speech.audio import Audio, AudioError, decode, encode, trim
from tests.unit.stages.speech.fakes import RATE, pcm_wav, streamed_wav, wav

PCM_FLOAT = struct.pack("<HHIIHH", 3, 1, RATE, RATE * 4, 4, 32)


def quiet_runs(samples: tuple[int, ...], level: int) -> list[int]:
    return [
        len(list(run))
        for silent, run in itertools.groupby(samples, key=lambda sample: abs(sample) < level)
        if silent
    ]


class DecodeTest(unittest.TestCase):
    def test_a_mono_16_bit_wav_gives_its_rate_and_samples(self) -> None:
        samples = (0, -32768, 32767, 1, -1)
        self.assertEqual(decode(wav(samples, rate=22050)), Audio(22050, samples))

    def test_a_streamed_wav_without_lengths_is_read_to_its_end(self) -> None:
        pcm = struct.pack("<4h", 0, 500, -500, 0)
        self.assertEqual(decode(streamed_wav(pcm)), Audio(RATE, (0, 500, -500, 0)))

    def test_a_half_sample_at_the_end_is_dropped(self) -> None:
        pcm = struct.pack("<2h", 7, -7) + b"\x01"
        self.assertEqual(decode(streamed_wav(pcm)).samples, (7, -7))

    def test_audio_that_is_not_mono_16_bit_is_rejected(self) -> None:
        for frames, channels, width, message in (
            (b"\x00\x00\x00\x00", 2, 2, "holds 2-channel 16-bit audio, not mono 16-bit audio"),
            (b"\x80", 1, 1, "holds 1-channel 8-bit audio, not mono 16-bit audio"),
        ):
            with self.subTest(channels=channels, width=width):
                with self.assertRaises(AudioError) as raised:
                    decode(pcm_wav(frames, RATE, channels, width))
                self.assertEqual(str(raised.exception), message)

    def test_data_that_is_not_a_pcm_wav_file_is_rejected(self) -> None:
        header = b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00"
        for data, message in (
            (b'{"detail": "x"}', "is not a PCM WAV file: file does not start with RIFF id"),
            (
                header + PCM_FLOAT + b"data\x00\x00\x00\x00",
                "is not a PCM WAV file: unknown format: 3",
            ),
            (header[:6], "ends inside its WAV header"),
        ):
            with self.subTest(data=data):
                with self.assertRaises(AudioError) as raised:
                    decode(data)
                self.assertEqual(str(raised.exception), message)


class EncodeTest(unittest.TestCase):
    def test_audio_is_written_as_a_mono_16_bit_wav_at_its_rate(self) -> None:
        data = encode(Audio(16000, (3, -32768, 32767)))
        with wave.open(io.BytesIO(data), "rb") as reader:
            self.assertEqual(
                (reader.getnchannels(), reader.getsampwidth(), reader.getframerate()), (1, 2, 16000)
            )
            self.assertEqual(reader.readframes(3), struct.pack("<3h", 3, -32768, 32767))

    @given(st.lists(st.integers(min_value=-32768, max_value=32767)), st.integers(1, 192000))
    def test_decoding_reverses_encoding(self, samples: list[int], rate: int) -> None:
        audio = Audio(rate, tuple(samples))
        self.assertEqual(decode(encode(audio)), audio)


class TrimTest(unittest.TestCase):
    def test_silence_before_the_first_and_after_the_last_sound_is_removed(self) -> None:
        audio = Audio(1000, (0, 3, -120, 0, 0, 400, 2, 0))
        self.assertEqual(trim(audio, -50, 1.0), Audio(1000, (-120, 0, 0, 400)))

    def test_a_pause_longer_than_the_cap_keeps_only_its_start(self) -> None:
        audio = Audio(1000, (500, 1, 2, 3, 4, 5, -500, 6, 7, -500))
        self.assertEqual(trim(audio, -40, 0.003), Audio(1000, (500, 1, 2, 3, -500, 6, 7, -500)))

    def test_a_pause_exactly_as_long_as_the_cap_is_kept(self) -> None:
        audio = Audio(1000, (500, 0, 0, 0, 500))
        self.assertEqual(trim(audio, -40, 0.003), audio)

    def test_a_sample_at_the_silence_level_is_sound(self) -> None:
        audio = Audio(1000, (16422, 16423, -16423, 16422, 0))
        self.assertEqual(trim(audio, -6, 0.001).samples, (16423, -16423))

    def test_a_take_without_sound_is_rejected(self) -> None:
        with self.assertRaises(AudioError) as raised:
            trim(Audio(RATE, (0, 100, -100)), -50, 0.5)
        self.assertEqual(str(raised.exception), "holds no sound above -50 dBFS")

    @given(
        st.lists(st.integers(min_value=-2000, max_value=2000), min_size=1),
        st.integers(min_value=1, max_value=8),
    )
    def test_a_trimmed_take_starts_and_ends_loud_with_short_pauses(
        self, samples: list[int], longest: int
    ) -> None:
        level = 1037
        if all(abs(sample) < level for sample in samples):
            return
        kept = trim(Audio(1000, tuple(samples)), -30, longest / 1000).samples
        self.assertGreaterEqual(min(abs(kept[0]), abs(kept[-1])), level)
        self.assertLessEqual(max(quiet_runs(kept, level), default=0), longest)
        self.assertEqual(
            [sample for sample in kept if abs(sample) >= level],
            [sample for sample in samples if abs(sample) >= level],
        )
