import itertools
import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from animonio.spec.models import Project
from animonio.stages.timeline.layout import (
    TIMELINE,
    Layout,
    LineTime,
    SceneTime,
    TimelineError,
    durations,
    layout,
    read,
    write,
)

NOISE = 1e-6
SECONDS = st.floats(min_value=0, max_value=5)


def line(line_id: str, hold: float = 0.0) -> dict[str, Any]:
    return {"id": line_id, "voice": "narrator", "text": "Hi.", "hold": hold}


def scene(scene_id: str, *lines: dict[str, Any], **fields: object) -> dict[str, Any]:
    return {"id": scene_id, "lines": list(lines), **fields}


def project(
    *scenes: dict[str, Any],
    fps: int = 30,
    gaps: tuple[float, float] = (0.35, 0.8),
    bpm: float | None = None,
) -> Project:
    return Project.model_validate(
        {
            "format": {"width": 1920, "height": 1080, "fps": fps},
            "voices": {"narrator": {"engine": "speech", "model": "kokoro", "voice": "af_heart"}},
            "assets": {"bed": "bed.mp3"},
            "timeline": {"line_gap": gaps[0], "scene_gap": gaps[1]},
            "music": {"asset": "bed", "bpm": bpm},
            "scenes": list(scenes),
        }
    )


@st.composite
def projects(draw: st.DrawFn) -> tuple[Project, dict[str, float]]:
    line_gap = draw(SECONDS)
    takes: dict[str, float] = {}
    scenes = []
    for index in range(draw(st.integers(min_value=1, max_value=5))):
        lines = []
        for number in range(draw(st.integers(min_value=0, max_value=4))):
            line_id = f"s{index}-l{number}"
            takes[line_id] = draw(st.floats(min_value=0.0001, max_value=20))
            lines.append(line(line_id, draw(SECONDS)))
        shortest = draw(st.floats(min_value=0 if lines else 0.001, max_value=30))
        scenes.append(scene(f"s{index}", *lines, min_duration=shortest))
    planned = project(
        *scenes,
        fps=draw(st.integers(min_value=1, max_value=120)),
        gaps=(line_gap, line_gap + draw(st.floats(min_value=0.001, max_value=5))),
        bpm=draw(st.none() | st.floats(min_value=1, max_value=300)),
    )
    return planned, takes


class LayoutTest(unittest.TestCase):
    def rounded_up(self, frames: int, seconds: float, fps: int) -> None:
        self.assertGreaterEqual(frames, seconds * fps - NOISE)
        self.assertLess(frames, seconds * fps + 1)

    def test_seconds_round_up_to_whole_frames_without_noise(self) -> None:
        for seconds, fps, expected in (
            (1.0, 30, 30),
            (1.01, 30, 31),
            (1 / 24000, 30, 1),
            (2.0, 1, 2),
            (0.1, 30, 3),
            (58 / 30, 30, 58),
            (3.0000004, 1, 3),
            (3.000004, 1, 4),
        ):
            with self.subTest(seconds=seconds, fps=fps):
                laid = layout(project(scene("title", min_duration=seconds), fps=fps), {})
                self.assertEqual(laid.frames, expected)

    def test_lines_of_a_scene_follow_each_other_after_the_line_gap(self) -> None:
        laid = layout(project(scene("intro", line("a"), line("b"))), {"a": 1.0, "b": 0.5})
        lines = (LineTime("a", 12, 42), LineTime("b", 53, 68))
        self.assertEqual(laid, Layout(30, 80, (SceneTime("intro", 0, 80, lines),)))

    def test_a_scene_change_leaves_the_scene_gap(self) -> None:
        planned = project(scene("intro", line("a")), scene("steps", line("b")))
        self.assertEqual(
            layout(planned, {"a": 1.0, "b": 1.0}).scenes,
            (
                SceneTime("intro", 0, 54, (LineTime("a", 12, 42),)),
                SceneTime("steps", 54, 108, (LineTime("b", 66, 96),)),
            ),
        )

    def test_an_odd_scene_gap_gives_its_larger_half_to_the_start_of_the_next_scene(self) -> None:
        planned = project(
            scene("intro", line("a", hold=1.0)),
            scene("steps", line("b"), min_duration=6.9),
            fps=10,
            gaps=(0.85, 3.22),
        )
        self.assertEqual(
            layout(planned, {"a": 0.5, "b": 16.9}).scenes,
            (
                SceneTime("intro", 0, 48, (LineTime("a", 17, 22),)),
                SceneTime("steps", 48, 250, (LineTime("b", 65, 234),)),
            ),
        )

    def test_a_scene_after_one_without_lines_starts_like_the_first_one(self) -> None:
        planned = project(
            scene("title", min_duration=7.6), scene("intro", line("a")), fps=119, gaps=(0.79, 2.59)
        )
        self.assertEqual(
            layout(planned, {"a": 7.6}).scenes,
            (
                SceneTime("title", 0, 905, ()),
                SceneTime("intro", 905, 2119, (LineTime("a", 1060, 1965),)),
            ),
        )

    def test_a_hold_keeps_silence_after_its_line_inside_the_scene(self) -> None:
        planned = project(scene("intro", line("a", hold=0.5), line("b", hold=0.5)))
        lines = (LineTime("a", 12, 42), LineTime("b", 68, 98))
        self.assertEqual(
            layout(planned, {"a": 1.0, "b": 1.0}).scenes, (SceneTime("intro", 0, 125, lines),)
        )

    def test_a_scene_lasts_at_least_its_minimum_and_the_next_one_starts_after_the_line_gap(
        self,
    ) -> None:
        planned = project(scene("intro", line("a"), min_duration=5.0), scene("steps", line("b")))
        self.assertEqual(
            layout(planned, {"a": 1.0, "b": 1.0}).scenes,
            (
                SceneTime("intro", 0, 150, (LineTime("a", 12, 42),)),
                SceneTime("steps", 150, 203, (LineTime("b", 161, 191),)),
            ),
        )

    def test_a_line_gap_above_half_the_scene_gap_comes_before_the_first_line(self) -> None:
        planned = project(scene("intro", line("a")), gaps=(0.5, 0.6))
        self.assertEqual(
            layout(planned, {"a": 1.0}).scenes,
            (SceneTime("intro", 0, 54, (LineTime("a", 15, 45),)),),
        )

    def test_scenes_without_lines_keep_their_length_and_the_others_snap(self) -> None:
        planned = project(
            scene("title", min_duration=2.0),
            scene("intro", line("a")),
            scene("outro", min_duration=1.0),
            bpm=100,
        )
        self.assertEqual(
            layout(planned, {"a": 1.0}),
            Layout(
                30,
                147,
                (
                    SceneTime("title", 0, 60, ()),
                    SceneTime("intro", 60, 117, (LineTime("a", 72, 102),)),
                    SceneTime("outro", 117, 147, ()),
                ),
            ),
        )

    def test_a_scene_without_lines_lasts_at_least_one_frame(self) -> None:
        planned = project(scene("title", min_duration=1e-9), scene("outro", min_duration=1e-9))
        self.assertEqual(
            layout(planned, {}),
            Layout(30, 2, (SceneTime("title", 0, 1, ()), SceneTime("outro", 1, 2, ()))),
        )

    def ends(
        self, end: int, take: float, hold: float = 0.0, shortest: float = 0.0, **setup: Any
    ) -> None:
        intro = scene("intro", line("a", hold), min_duration=shortest)
        laid = layout(project(intro, **setup), {"a": take})
        self.assertEqual((laid.frames, laid.scenes[0].end), (end, end))

    def test_a_scene_ends_on_the_nearest_half_beat(self) -> None:
        self.ends(50, 1.0, bpm=90)

    def test_a_scene_never_ends_before_its_last_line_or_its_minimum(self) -> None:
        self.ends(120, 58 / 30, bpm=15)
        self.ends(120, 1.0, shortest=2.5, bpm=15)
        self.ends(60, 1.0, shortest=2.0, bpm=60)

    def test_the_nearest_half_beat_is_measured_from_its_exact_position(self) -> None:
        self.ends(225, 5.3, fps=25, gaps=(0.88, 3.78), bpm=120)
        self.ends(77, 2.0, 2.566, fps=12, gaps=(1.05, 1.18), bpm=89.03)

    def test_of_two_equally_near_half_beats_the_even_one_counts(self) -> None:
        self.ends(360, 1.599125, 2.886, fps=48, gaps=(0.74, 3.05), bpm=240)
        self.ends(48, 3.8, fps=10, bpm=75)

    def test_a_half_beat_between_two_frames_falls_on_the_even_one(self) -> None:
        self.ends(1112, 9.4, 0.25, fps=100, gaps=(0.91, 1.06), bpm=240)
        self.ends(98, 4.8, fps=12, gaps=(0.56, 3.24), bpm=96)

    def test_half_beats_are_floating_point_numbers(self) -> None:
        self.ends(502, 9.479541666666666, 0.5, fps=44, gaps=(0.42, 1.49), bpm=150)

    @given(projects())
    def test_every_time_is_a_whole_frame_and_scenes_are_contiguous(
        self, generated: tuple[Project, dict[str, float]]
    ) -> None:
        laid = layout(*generated)
        self.assertEqual(laid.fps, generated[0].format.fps)
        self.assertEqual(laid.scenes[0].start, 0)
        for before, after in itertools.pairwise(laid.scenes):
            self.assertEqual(after.start, before.end)
        self.assertEqual(laid.frames, laid.scenes[-1].end)
        for timed in laid.scenes:
            self.assertLess(timed.start, timed.end)
            times = [timed.start, timed.end]
            times += [time for said in timed.lines for time in (said.start, said.end)]
            self.assertEqual({type(time) for time in times}, {int})

    @given(projects())
    def test_lines_last_as_long_as_their_takes_and_keep_the_gaps(
        self, generated: tuple[Project, dict[str, float]]
    ) -> None:
        planned, takes = generated
        fps, gaps = planned.format.fps, planned.timeline
        spoken = None
        for timed, source in zip(layout(planned, takes).scenes, planned.scenes, strict=True):
            for index, (said, spec) in enumerate(zip(timed.lines, source.lines, strict=True)):
                self.rounded_up(said.end - said.start, takes[spec.id], fps)
                before = timed.lines[index - 1].end if index else timed.start
                hold = source.lines[index - 1].hold if index else 0
                self.assertGreaterEqual(
                    said.start - before, (hold + gaps.line_gap) * fps - 2 * NOISE
                )
                if spoken is not None and not index:
                    self.assertGreaterEqual(said.start - spoken, gaps.scene_gap * fps - 2 * NOISE)
                spoken = said.end + spec.hold * fps
            if not source.lines:
                spoken = None
            elif spoken is not None:
                self.assertGreaterEqual(timed.end, spoken - NOISE)
            self.assertGreaterEqual(timed.end - timed.start, source.min_duration * fps - NOISE)

    @given(projects())
    def test_with_a_tempo_every_scene_with_lines_ends_on_a_half_beat(
        self, generated: tuple[Project, dict[str, float]]
    ) -> None:
        planned, takes = generated
        if planned.music is None or planned.music.bpm is None:
            return
        half_beat = 30 * planned.format.fps / Fraction(planned.music.bpm)
        for timed in layout(planned, takes).scenes:
            if timed.lines:
                exact = round(timed.end / half_beat) * half_beat
                self.assertLessEqual(abs(timed.end - exact), 0.5 + NOISE)


class WorkTest(unittest.TestCase):
    work: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.work = Path(workspace.name)
        self.path = self.work / TIMELINE
        self.planned = project(scene("intro", line("a")), scene("steps", line("b")))

    def takes(self, **lengths: float) -> None:
        manifest = {
            name: {"take": f"takes/{name}.wav", "duration": length}
            for name, length in lengths.items()
        }
        (self.work / "takes.json").write_text(json.dumps(manifest), encoding="utf-8")


class DurationsTest(WorkTest):
    def test_every_line_takes_the_duration_of_its_take(self) -> None:
        self.takes(a=1.0, b=0.5, old=2.0)
        self.assertEqual(durations(self.planned, self.work), {"a": 1.0, "b": 0.5})

    def test_lines_without_a_take_are_named(self) -> None:
        planned = project(scene("intro", line("a")), scene("steps", line("b"), line("c")))
        manifest = self.work / "takes.json"
        for lengths, missing in (({}, "a, b, c"), ({"a": 1.0, "c": 1.0}, "b")):
            with self.subTest(missing=missing):
                if lengths:
                    self.takes(**lengths)
                with self.assertRaises(TimelineError) as raised:
                    durations(planned, self.work)
                self.assertEqual(
                    str(raised.exception),
                    f"no take in {manifest} for {missing}; run animonio speak first",
                )


class WriteTest(WorkTest):
    def test_the_timeline_is_written_in_frames(self) -> None:
        self.takes(a=1.0, b=1.0)
        written = write(self.planned, self.work)
        self.assertEqual((written.path, written.layout.frames), (self.path, 108))
        intro = {"id": "intro", "start": 0, "end": 54}
        steps = {"id": "steps", "start": 54, "end": 108}
        expected = {
            "fps": 30,
            "frames": 108,
            "scenes": [
                {**intro, "lines": [{"id": "a", "start": 12, "end": 42}]},
                {**steps, "lines": [{"id": "b", "start": 66, "end": 96}]},
            ],
        }
        self.assertEqual(
            self.path.read_text(encoding="utf-8"), json.dumps(expected, indent=2) + "\n"
        )

    def test_a_project_without_lines_needs_no_takes_and_creates_the_work_directory(self) -> None:
        work = self.work / "build" / "title"
        written = write(project(scene("title", min_duration=2.0)), work)
        self.assertEqual((written.path, written.layout.frames), (work / TIMELINE, 60))
        self.assertTrue(written.path.is_file())

    def test_the_first_scene_that_moved_or_is_new_is_reported(self) -> None:
        self.takes(a=1.0, b=1.0, c=1.0)
        intro, steps, outro = (
            scene("intro", line("a")),
            scene("steps", line("b")),
            scene("outro", line("c")),
        )
        for scenes, changed, report in (
            ((intro, steps), "intro", "108 frames at 30 fps, scene intro changed first"),
            ((intro, steps), None, "108 frames at 30 fps, no scene changed"),
            ((intro, steps, outro), "outro", "162 frames at 30 fps, scene outro changed first"),
            ((intro, steps), None, "108 frames at 30 fps, no scene changed"),
            ((steps,), "steps", "54 frames at 30 fps, scene steps changed first"),
        ):
            with self.subTest(report=report):
                written = write(project(*scenes), self.work)
                self.assertEqual((written.changed, written.report), (changed, report))
                self.assertFalse(written.replaced)
        write(self.planned, self.work)
        self.takes(a=1.0, b=2.0)
        self.assertEqual(write(self.planned, self.work).changed, "steps")

    def test_a_damaged_timeline_is_replaced_and_reported(self) -> None:
        self.takes(a=1.0, b=1.0)
        whole = write(self.planned, self.work).layout
        for damaged in (b"", b"not json", b"\xff\xfe", b'{"fps": 30, "frames": 1}'):
            with self.subTest(damaged=damaged):
                self.path.write_bytes(damaged)
                written = write(self.planned, self.work)
                self.assertTrue(written.replaced)
                self.assertEqual(
                    written.report,
                    "108 frames at 30 fps, replaced a damaged timeline.json, "
                    "scene intro changed first",
                )
                self.assertEqual(read(self.planned, self.work), whole)

    def test_a_timeline_without_permission_to_read_or_write_it_stops_the_run(self) -> None:
        self.takes(a=1.0, b=1.0)
        for mode, problem in ((0o200, "read"), (0o400, "written")):
            with self.subTest(problem=problem):
                self.path.write_text("not json", encoding="utf-8")
                self.path.chmod(mode)
                with self.assertRaises(TimelineError) as raised:
                    write(self.planned, self.work)
                self.path.chmod(0o600)
                self.assertEqual(
                    str(raised.exception), f"{self.path} cannot be {problem}: Permission denied"
                )
                self.assertEqual(self.path.read_text(encoding="utf-8"), "not json")


class ReadTest(WorkTest):
    def refused(self, planned: Project, message: str) -> None:
        with self.assertRaises(TimelineError) as raised:
            read(planned, self.work)
        self.assertEqual(str(raised.exception), message)

    def test_reads_back_the_written_timeline(self) -> None:
        self.takes(a=1.0, b=1.0)
        written = write(self.planned, self.work)
        self.assertEqual(read(self.planned, self.work), written.layout)

    def test_a_missing_timeline_asks_for_animonio_timeline(self) -> None:
        self.refused(self.planned, f"no timeline at {self.path}; run animonio timeline first")

    def test_a_file_that_is_no_timeline_asks_for_animonio_timeline_again(self) -> None:
        for text in ("not json", '{"fps": 30, "frames": 1}'):
            with self.subTest(text=text):
                self.path.write_text(text, encoding="utf-8")
                self.refused(
                    self.planned, f"{self.path} is not a timeline; run animonio timeline again"
                )

    def test_a_timeline_that_cannot_be_read_is_named_with_the_reason(self) -> None:
        self.path.mkdir()
        self.refused(self.planned, f"{self.path} cannot be read: Is a directory")

    def test_a_timeline_of_other_scenes_lines_or_fps_asks_for_animonio_timeline_again(
        self,
    ) -> None:
        self.takes(a=1.0, b=1.0)
        write(self.planned, self.work)
        for planned in (
            project(scene("intro", line("a")), scene("steps", line("b")), fps=25),
            project(scene("intro", line("a")), scene("outro", line("b"))),
            project(scene("intro", line("a")), scene("steps", line("c"))),
            project(scene("intro", line("a"), line("b"))),
        ):
            with self.subTest(planned=planned):
                self.refused(
                    planned,
                    f"{self.path} lays out other scenes, lines, or fps; "
                    "run animonio timeline again",
                )
