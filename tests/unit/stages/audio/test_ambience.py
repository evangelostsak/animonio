import unittest
from typing import Any

from animonio.spec.models import Ambience, Project
from animonio.stages.audio.ambience import Bed, beds, chain, layered
from animonio.stages.timeline.layout import Layout, SceneTime
from tests.unit.pipeline.documents import minimal

FOREST = {"asset": "forest", "gain": 0.2}
RIVER = {"asset": "river"}


def project(*ambiences: dict[str, Any] | None) -> Project:
    document = minimal()
    document["assets"] = {"forest": "forest.ogg", "river": "river.ogg"}
    document["scenes"] = [
        {"id": f"scene-{index}", "min_duration": 1, "ambience": ambience}
        for index, ambience in enumerate(ambiences)
    ]
    return Project.model_validate(document)


def laid(*ends: int) -> Layout:
    """Returns scenes in a row at 10 frames per second that end with these frames."""
    starts = (0, *ends)
    scenes = [
        SceneTime(f"scene-{index}", start, end, ())
        for index, (start, end) in enumerate(zip(starts, ends, strict=False))
    ]
    return Layout(10, ends[-1], tuple(scenes))


class BedsTest(unittest.TestCase):
    forest = Ambience(asset="forest", gain=0.2)
    river = Ambience(asset="river")

    def test_a_scene_without_an_ambience_has_no_bed(self) -> None:
        self.assertEqual(beds(project(None, None), laid(20, 40)), [])

    def test_one_ambience_comes_in_at_the_start_and_goes_on_to_the_end(self) -> None:
        self.assertEqual(beds(project(FOREST), laid(20)), [Bed(self.forest, 0, 96000, 24000, 0)])

    def test_one_fades_over_into_the_next_around_the_cut(self) -> None:
        self.assertEqual(
            beds(project(FOREST, RIVER), laid(20, 50)),
            [
                Bed(self.forest, 0, 96000 + 24000, 24000, 48000),
                Bed(self.river, 96000 - 24000, 240000, 48000, 0),
            ],
        )

    def test_scenes_in_a_row_with_the_same_ambience_share_one_bed(self) -> None:
        self.assertEqual(
            beds(project(RIVER, FOREST, FOREST, RIVER), laid(20, 40, 60, 80)),
            [
                Bed(self.river, 0, 96000 + 24000, 24000, 48000),
                Bed(self.forest, 96000 - 24000, 288000 + 24000, 48000, 48000),
                Bed(self.river, 288000 - 24000, 384000, 48000, 0),
            ],
        )

    def test_the_same_sound_at_another_level_is_a_bed_of_its_own(self) -> None:
        louder = {**FOREST, "gain": 0.4}
        self.assertEqual(
            [bed.ambience.gain for bed in beds(project(FOREST, louder), laid(20, 40))], [0.2, 0.4]
        )

    def test_an_ambience_fades_into_and_out_of_scenes_without_one(self) -> None:
        self.assertEqual(
            beds(project(None, FOREST, None), laid(20, 40, 60)),
            [Bed(self.forest, 96000 - 24000, 192000 + 24000, 48000, 48000)],
        )

    def test_a_short_scene_shortens_the_fades_at_both_of_its_ends(self) -> None:
        self.assertEqual(
            beds(project(FOREST, RIVER, FOREST), laid(20, 24, 44)),
            [
                Bed(self.forest, 0, 96000 + 9600, 24000, 19200),
                Bed(self.river, 96000 - 9600, 115200 + 9600, 19200, 19200),
                Bed(self.forest, 115200 - 9600, 211200, 19200, 0),
            ],
        )
        self.assertEqual(beds(project(RIVER), laid(4)), [Bed(self.river, 0, 19200, 9600, 0)])

    def test_a_scene_of_an_odd_number_of_samples_fades_over_whole_samples(self) -> None:
        short = Layout(7, 1, (SceneTime("scene-0", 0, 1, ()),))
        self.assertEqual(beds(project(RIVER), short), [Bed(self.river, 0, 6857, 3428, 0)])


class ChainTest(unittest.TestCase):
    ambience = Ambience(asset="forest")

    def test_a_bed_is_levelled_cut_faded_at_equal_power_and_placed(self) -> None:
        self.assertEqual(
            chain("[2:a]", -26.4912, Bed(self.ambience, 72000, 216000, 48000, 19200)),
            "[2:a]aresample=48000,aformat=channel_layouts=stereo,"
            "aloop=loop=-1:size=144000,atrim=end_sample=144000,volume=-26.49dB,"
            "afade=t=in:start_sample=0:nb_samples=48000:curve=qsin,"
            "afade=t=out:start_sample=124800:nb_samples=19200:curve=qsin,"
            "adelay=delays=72000S:all=1",
        )

    def test_the_last_bed_leaves_the_end_to_the_fade_of_the_whole_mix(self) -> None:
        self.assertEqual(
            chain("[1:a]", 0.0, Bed(self.ambience, 0, 96000, 24000, 0)),
            "[1:a]aresample=48000,aformat=channel_layouts=stereo,"
            "aloop=loop=-1:size=96000,atrim=end_sample=96000,volume=0.00dB,"
            "afade=t=in:start_sample=0:nb_samples=24000:curve=qsin,"
            "adelay=delays=0S:all=1",
        )

    def test_all_beds_are_added_up_to_the_length_of_the_video(self) -> None:
        self.assertEqual(
            layered(["ONE", "TWO"], 96000),
            "ONE[b0];TWO[b1];[b0][b1]amix=inputs=2:normalize=0:duration=longest,"
            "apad=whole_len=96000,atrim=end_sample=96000",
        )
