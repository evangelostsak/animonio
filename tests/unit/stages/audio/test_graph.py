import unittest

from hypothesis import given
from hypothesis import strategies as st

from animonio.stages.audio.graph import (
    ALONE,
    bed,
    conformed,
    ducked,
    exact,
    limited,
    measuring,
    mono,
    outside,
    repeated,
    samples,
    selecting,
    speech,
    summed,
    voice_alone,
    within,
)

CHAIN = (
    "highpass=f=80,acompressor=threshold=0.125:ratio=3:attack=5:release=50,deesser=i=0.4,"
    "aformat=channel_layouts=stereo"
)


class SamplesTest(unittest.TestCase):
    def test_frames_become_samples_at_48_khz(self) -> None:
        self.assertEqual(samples(414, 30), 662400)
        self.assertEqual(samples(1, 7), 6857)
        self.assertEqual(samples(2, 7), 13714)

    @given(st.integers(min_value=0, max_value=10**6), st.sampled_from([24, 25, 30, 50, 60]))
    def test_whole_samples_per_frame_add_up_exactly(self, frames: int, fps: int) -> None:
        self.assertEqual(samples(frames, fps), frames * (48000 // fps))


class SpeechTest(unittest.TestCase):
    def test_every_take_is_placed_at_its_start_and_runs_through_the_voice_chain(self) -> None:
        self.assertEqual(
            speech([(24000, -3.004), (262400, 1.5)], 662400),
            "[0:a]aresample=48000,volume=-3.00dB,adelay=delays=24000S:all=1[t0];"
            "[1:a]aresample=48000,volume=1.50dB,adelay=delays=262400S:all=1[t1];"
            "[t0][t1]amix=inputs=2:normalize=0:duration=longest,"
            f"apad=whole_len=662400,atrim=end_sample=662400,{CHAIN}",
        )

    def test_a_take_is_made_mono_and_repeated_ten_times_to_be_measured(self) -> None:
        self.assertEqual(
            repeated(mono("[0:a]")),
            "[0:a]aresample=48000,aformat=channel_layouts=mono,aloop=loop=9:size=2147483647",
        )

    def test_a_timeline_without_lines_speaks_silence(self) -> None:
        self.assertEqual(speech([], 96000), "anullsrc=r=48000:cl=stereo,atrim=end_sample=96000")

    def test_exact_pads_and_trims_to_the_length(self) -> None:
        self.assertEqual(exact(100), "apad=whole_len=100,atrim=end_sample=100")


class MusicTest(unittest.TestCase):
    def test_the_music_is_conformed_to_48_khz_stereo_and_loops_at_its_gain(self) -> None:
        self.assertEqual(conformed("[2:a]"), "[2:a]aresample=48000,aformat=channel_layouts=stereo")
        self.assertEqual(
            bed("[2:a]", -26.4912, 9600),
            "[2:a]aresample=48000,aformat=channel_layouts=stereo,"
            "aloop=loop=-1:size=9600,atrim=end_sample=9600,volume=-26.49dB",
        )

    def test_the_voice_alone_is_only_levelled(self) -> None:
        self.assertEqual(voice_alone("VOICE", -0.844), "VOICE,volume=-0.84dB[voice]")

    def test_a_bed_is_ducked_under_the_voice_trimmed_and_faded_out(self) -> None:
        self.assertEqual(
            ducked("MUSIC", 662400),
            "[0:a]apad[key];MUSIC[bed];"
            "[bed][key]sidechaincompress=threshold=0.04:ratio=6:attack=20:release=400,"
            "atrim=end_sample=662400,afade=t=out:start_sample=566400:nb_samples=96000[out]",
        )

    def test_a_mix_shorter_than_the_fade_fades_out_from_its_start(self) -> None:
        self.assertTrue(
            ducked("MUSIC", 48000).endswith(
                "atrim=end_sample=48000,afade=t=out:start_sample=0:nb_samples=48000[out]"
            )
        )

    def test_the_stems_are_added_up_as_long_as_the_voice(self) -> None:
        self.assertEqual(summed(1), "[0:a]anull")
        self.assertEqual(summed(3), "[0:a][1:a][2:a]amix=inputs=3:normalize=0:duration=first")


class LoudnessTest(unittest.TestCase):
    def test_measuring_ends_in_the_true_peak_scanner(self) -> None:
        self.assertEqual(
            measuring("[0:a]anull"), "[0:a]anull,ebur128=peak=true:framelog=quiet[out]"
        )

    def test_the_mix_is_played_at_one_gain_and_its_true_peaks_are_limited(self) -> None:
        self.assertEqual(
            limited(summed(2), 6.984, -1.5, 9600),
            "[0:a][1:a]amix=inputs=2:normalize=0:duration=first,volume=6.98dB,aresample=192000,"
            "alimiter=limit=0.8222:level=false:attack=5:release=100:latency=true,"
            "aresample=48000,apad=whole_len=9600,atrim=end_sample=9600[out]",
        )
        self.assertIn(",volume=-0.50dB,", limited(ALONE, -0.5, -20.0, 9600))
        self.assertIn("limit=0.0977:", limited(ALONE, -0.5, -20.0, 9600))


class SelectingTest(unittest.TestCase):
    SPANS = ((0.5, 5.1), (5.5, 11.5))

    def test_the_spans_of_the_lines_are_selected_in_10_ms_slices(self) -> None:
        self.assertEqual(
            selecting(within(self.SPANS)),
            "[0:a]asetnsamples=n=480,aselect='gte(t,0.5)*lt(t,5.1)+gte(t,5.5)*lt(t,11.5)',"
            "asetpts=N/SR/TB",
        )

    def test_everything_outside_the_lines_is_selected_between_them(self) -> None:
        self.assertEqual(
            selecting(outside(self.SPANS)),
            "[0:a]asetnsamples=n=480,aselect='not(gte(t,0.5)*lt(t,5.1)+gte(t,5.5)*lt(t,11.5))',"
            "asetpts=N/SR/TB",
        )
