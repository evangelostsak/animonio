import json
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from animonio.spec.models import Project
from animonio.stages.audio.sounds import called, effects, problems, used
from animonio.stages.qa.probe import ProbeError
from tests.unit.pipeline.documents import minimal

DIRECTORY = Path("project")
BROKEN = "ffprobe exited with status 1: Invalid data found"


def project(*scenes: dict[str, Any], **fields: Any) -> Project:
    names = ("bark", "bed", "forest", "paper", "step", "wind")
    document = minimal() | {"assets": {name: f"sounds/{name}.ogg" for name in names}} | fields
    document["scenes"] = [
        {"id": f"scene-{index}", "min_duration": 1} | scene for index, scene in enumerate(scenes)
    ]
    return Project.model_validate(document)


EVERYTHING = project(
    {"ambience": {"asset": "wind"}, "footsteps": {"asset": "step"}, "background": "paper"},
    {"ambience": {"asset": "forest"}, "sounds": [{"asset": "bark"}, {"asset": "bark", "after": 1}]},
    music={"asset": "bed"},
)


class Probe:
    def __init__(self, printed: dict[str, str | None]) -> None:
        """Args:
        printed: what ffprobe prints about a file by its name, None for one that it cannot read.
        """
        self.printed = printed
        self.calls: list[list[str]] = []

    def __call__(self, arguments: Sequence[str]) -> str:
        self.calls.append(list(arguments))
        found = self.printed.get(Path(arguments[-1]).name, frames(0, 1024))
        if found is None:
            raise ProbeError(BROKEN)
        return found


def frames(*samples: int) -> str:
    return json.dumps({"frames": [{"nb_samples": count} for count in samples]})


class UsedTest(unittest.TestCase):
    def test_every_asset_that_the_mix_plays_is_named_once(self) -> None:
        self.assertEqual(used(EVERYTHING), ["bark", "bed", "forest", "step", "wind"])
        self.assertEqual(effects(EVERYTHING), ["bark", "step"])

    def test_a_project_without_sounds_plays_nothing(self) -> None:
        self.assertEqual((used(project({})), effects(project({}))), ([], []))

    def test_a_character_makes_a_sound_only_where_an_act_says_so(self) -> None:
        dog = {"type": "character", "character": "rex"}
        silent = {
            "elements": [{"type": "text", "text": "Hi."}, dog | {"acts": [{"look": "ahead"}]}]
        }
        barks = {"elements": [dog, dog | {"acts": [{"look": "ahead"}, {"sound": "bark"}]}]}
        self.assertFalse(called(project({}, silent)))
        self.assertTrue(called(project(silent, barks)))


class ProblemsTest(unittest.TestCase):
    def found(self, printed: dict[str, str | None]) -> list[str]:
        return [str(one) for one in problems(EVERYTHING, DIRECTORY, Probe(printed))]

    def test_ffprobe_decodes_the_start_of_every_sound(self) -> None:
        probe = Probe({})
        self.assertEqual(problems(EVERYTHING, DIRECTORY, probe), [])
        asked = "-select_streams a:0 -read_intervals %+#8 -show_entries frame=nb_samples -of json"
        self.assertEqual(
            probe.calls,
            [
                [*asked.split(" "), str(DIRECTORY / "sounds" / f"{name}.ogg")]
                for name in ("bark", "bed", "forest", "step", "wind")
            ],
        )

    def test_a_file_that_cannot_be_read_is_named_and_the_others_are_still_checked(self) -> None:
        self.assertEqual(
            self.found({"bark.ogg": None, "bed.ogg": "{}", "step.ogg": "[]"}),
            [
                f"assets.bark: 'sounds/bark.ogg' is no readable sound: {BROKEN}",
                "assets.bed: 'sounds/bed.ogg' holds no sound",
                (
                    "assets.step: 'sounds/step.ogg' is no readable sound: "
                    f"ffprobe described {DIRECTORY / 'sounds' / 'step.ogg'} without its sound"
                ),
            ],
        )

    def test_a_recording_is_checked_after_the_assets_and_named_with_its_line(self) -> None:
        lines = [
            {"id": "l01", "voice": "narrator", "text": "Hi."},
            *(
                {"id": name, "text": "Hi.", "recording": {"file": f"{name}.wav", "by": "ann"}}
                for name in ("l02", "l03", "l04")
            ),
        ]
        probe = Probe({"bed.ogg": "{}", "l02.wav": None, "l04.wav": frames(0)})
        value = project({}, {"lines": lines}, music={"asset": "bed"})
        self.assertEqual(
            [str(one) for one in problems(value, DIRECTORY, probe)],
            [
                "assets.bed: 'sounds/bed.ogg' holds no sound",
                (
                    "scenes[1].lines[1].recording.file: line l02: 'l02.wav' is no readable sound: "
                    f"{BROKEN}"
                ),
                "scenes[1].lines[3].recording.file: line l04: 'l04.wav' holds no sound",
            ],
        )
        self.assertEqual(
            [call[-1] for call in probe.calls[1:]],
            [str(DIRECTORY / f"{name}.wav") for name in ("l02", "l03", "l04")],
        )

    def test_a_file_that_decodes_to_nothing_holds_no_sound(self) -> None:
        self.assertEqual(
            self.found({"wind.ogg": frames(0, 0), "forest.ogg": frames(1)}),
            ["assets.wind: 'sounds/wind.ogg' holds no sound"],
        )
