import json
import math
import tempfile
import wave
from pathlib import Path

import numpy as np

from animonio.stages.compose.acting.lively.calls import (
    Call,
    calls,
    loudness,
    opened,
    voiced,
    write,
)
from tests.unit.character.figure.action.test_rig import CloseTest
from tests.unit.stages.compose.acting.lively.roles import DOG, character, dog, scenery

RATE = 1000


class CallsTest(CloseTest):
    folder: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.folder = Path(workspace.name)

    def sound(self, name: str, *parts: tuple[float, int], channels: int = 1) -> Path:
        """Args:
        name: the name of the file.
        parts: how long each part of the sound is, in seconds, and how far its samples go.
        channels: how many channels it has; the second one is silent.
        """
        waves = np.concatenate([np.full(round(length * RATE), loud) for length, loud in parts])
        samples = np.zeros((len(waves), channels), dtype="<i2")
        samples[:, 0] = waves
        path = self.folder / f"{name}.wav"
        with wave.open(str(path), "wb") as made:
            made.setnchannels(channels)
            made.setsampwidth(2)
            made.setframerate(RATE)
            made.writeframes(samples.tobytes())
        return path


class CallTest(CallsTest):
    def test_every_sound_of_the_acts_starts_when_its_act_does(self) -> None:
        made = scenery(
            dog(
                {"after": 1, "sound": "whine"},
                {"after": 0.25, "look": "viewer"},
                {"line": "l02", "sound": "bark"},
            )
        )
        self.assertEqual(
            calls(made.roles[0]),
            [
                Call(11, DOG.directory / "sounds" / "whine.wav"),
                Call(13, DOG.directory / "sounds" / "bark.wav"),
            ],
        )
        self.assertEqual(calls(scenery(character({"action": "wave"})).roles[0]), [])


class LoudnessTest(CallsTest):
    def test_a_sound_is_as_loud_in_each_frame_as_in_that_part_of_it(self) -> None:
        file = self.sound("bark", (0.1, 1000), (0.1, 4000), (0.1, -2000), (0.05, 0))
        self.assert_close(loudness(file, 10, 0), (0.25, 1, 0.5, 0))
        self.assert_close(loudness(file, 5, 0), (1, math.sqrt((4 * 2 / 3) / ((1 + 16) / 2))))

    def test_a_sound_that_starts_within_a_frame_is_heard_later(self) -> None:
        file = self.sound("late", (0.1, 3000))
        self.assert_close(loudness(file, 10, 0.05), (math.sqrt(0.5), 1))
        self.assert_close(loudness(file, 10, 0.075), (0.5, 1))

    def test_the_channels_count_together(self) -> None:
        file = self.sound("wide", (0.1, 1000), (0.1, 2000), channels=2)
        self.assert_close(loudness(file, 10, 0), (0.5, 1))

    def test_silence_opens_nothing(self) -> None:
        self.assert_close(loudness(self.sound("silent", (0.2, 0)), 10, 0), (0, 0))
        self.assert_close(loudness(self.sound("faint", (0.1, 0), (0.1, 1)), 10, 0), (0, 1))


class OpenedTest(CallsTest):
    def test_the_mouth_is_open_as_far_as_the_sound_is_loud(self) -> None:
        file = self.sound("bark", (0.1, 400), (0.1, 4000), (0.1, 1000))
        made = [Call(2, file)]
        for frame, part in ((0, 0), (19, 0), (20, 0.35), (21, 1), (22, 0.25), (23, 0), (99, 0)):
            with self.subTest(frame=frame):
                self.assertAlmostEqual(opened(made, frame, 10), part)
        self.assertEqual(opened([], 20, 10), 0)

    def test_the_louder_of_two_sounds_opens_it(self) -> None:
        rising = Call(2, self.sound("rising", (0.1, 1000), (0.1, 2000), (0.1, 4000)))
        falling = Call(2, self.sound("falling", (0.1, 4000), (0.1, 3000), (0.1, 1000)))
        for made in ([rising, falling], [falling, rising]):
            self.assert_close([opened(made, frame, 10) for frame in (20, 21, 22)], (1, 0.75, 1))

    def test_a_sound_starts_in_the_frame_that_shows_its_time(self) -> None:
        file = self.sound("bark", (0.1, 4000))
        for starts, fps, first, parts in (
            (2.05, 10, 20, (math.sqrt(0.5), 1)),
            (2, 10, 20, (1,)),
            (4.1, 30, 123, (1, 1, 1)),
        ):
            with self.subTest(starts=starts):
                made = [Call(starts, file)]
                found = [opened(made, at, fps) for at in range(first - 1, first + len(parts) + 1)]
                self.assert_close(found, (0, *parts, 0))


class VoicedTest(CloseTest):
    def test_a_muzzle_opens_its_jaw_and_somebody_else_the_lips(self) -> None:
        animal, person = (scenery(one).roles[0] for one in (dog(), character()))
        turns = {"jaw": (7.0, 1.0, 2.0, 3.0), "head": (4.0, 0.0, 0.0, 0.0)}
        shapes = {"mouth/d": 0.4, "eyes/half": 0.5}
        for part, jaw, lips in ((0, 7, 0.4), (0.1, 7, 0.4), (0.5, 14, 0.5), (1, 28, 1)):
            with self.subTest(part=part):
                found = voiced(animal, turns, shapes, part)
                self.assertEqual(found, (turns | {"jaw": (jaw, 1, 2, 3)}, shapes))
                found = voiced(person, turns, shapes, part)
                self.assertEqual(found, (turns, shapes | {"mouth/d": lips}))
        self.assertEqual(voiced(person, {}, {}, 0.5), ({}, {"mouth/d": 0.5}))
        self.assertEqual(voiced(person, {}, {}, 0), ({}, {}))


class WriteTest(CallsTest):
    def test_the_work_directory_receives_every_sound_and_when_it_is_made(self) -> None:
        barks = scenery(
            dog({"after": 0.123456, "sound": "bark"}, {"after": 2, "sound": "whine"}),
            character(),
            dog({"after": 1, "sound": "bark"}, id="sky"),
        )
        old = self.folder / "calls" / "companions"
        old.mkdir(parents=True)
        (old / "old.wav").touch()
        write({"walk": barks, "end": scenery(character())}, self.folder)
        text = (self.folder / "calls.json").read_text(encoding="utf-8")
        published = "calls/companions/dummy/v1/sounds"
        expected = {
            "walk": [
                {"at": 10.1235, "file": f"{published}/bark.wav"},
                {"at": 12.0, "file": f"{published}/whine.wav"},
                {"at": 11.0, "file": f"{published}/bark.wav"},
            ],
            "end": [],
        }
        self.assertEqual(text, json.dumps(expected, indent=2) + "\n")
        copied = [path for path in (self.folder / "calls").rglob("*") if path.is_file()]
        self.assertEqual(
            sorted(copied), [self.folder / published / f"{name}.wav" for name in ("bark", "whine")]
        )
        for path in copied:
            original = DOG.directory / "sounds" / path.name
            self.assertEqual(path.read_bytes(), original.read_bytes())

    def test_a_scene_without_sounds_leaves_an_empty_folder(self) -> None:
        write({"walk": scenery(dog())}, self.folder)
        self.assertEqual(list((self.folder / "calls").iterdir()), [])
        self.assertEqual(
            json.loads((self.folder / "calls.json").read_text(encoding="utf-8")), {"walk": []}
        )
