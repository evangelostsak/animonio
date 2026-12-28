import json
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import patch

from animonio.character.figure.files import read_surface
from animonio.spec.models import Project
from animonio.stages.compose.acting import direct, footsteps, surround
from animonio.stages.compose.acting.casting import cast
from animonio.stages.compose.acting.footsteps import walked, write
from animonio.stages.compose.acting.rehearse import guessed, sceneries
from animonio.stages.timeline.layout import layout
from tests.unit.character.figure.action.test_rig import CloseTest
from tests.unit.stages.compose.acting.lively.roles import DUMMY, character, dog, scenery
from tests.unit.stages.compose.acting.test_rehearse import RehearseTest, doll

ACROSS = {"go": {"x": 0.7}}


class WalkedTest(CloseTest):
    def test_a_foot_is_heard_whenever_it_comes_down_on_the_way(self) -> None:
        self.assert_close(walked(scenery(character(ACROSS))), [10.51, 10.91, 11.31, 11.71])

    def test_a_run_is_heard_as_well(self) -> None:
        self.assert_close(walked(scenery(character({**ACROSS, "action": "run"}))), [10.54, 10.86])

    def test_nobody_is_heard_who_stands_or_only_turns(self) -> None:
        for act in ({"face": "left"}, {"action": "jump"}, {"action": "wave"}):
            with self.subTest(act=act):
                self.assertEqual(walked(scenery(character(act))), [])

    def test_the_steps_of_a_turn_before_and_after_the_way_are_not_heard(self) -> None:
        late = character({"after": 1, "go": {"x": 0.55}})
        self.assert_close(walked(scenery(late)), [12.34, 12.74])

    def test_everybody_is_heard_in_the_order_of_time(self) -> None:
        other = character({"after": 0.2, "go": {"x": 0.5}}, x=0.3)
        both = walked(scenery(character(ACROSS), other))
        alone = [*walked(scenery(character(ACROSS))), *walked(scenery(other))]
        self.assertGreater(len(both), 4)
        self.assert_close(both, sorted(alone))

    def test_nobody_hears_paws(self) -> None:
        self.assertEqual(walked(scenery(dog(ACROSS))), [])
        both = walked(scenery(dog(ACROSS), character(ACROSS)))
        self.assertEqual(both, walked(scenery(character(ACROSS))))

    def test_a_character_is_heard_only_while_it_is_on_screen(self) -> None:
        shown = scenery(character(ACROSS), windows={0: (110, 125)})
        self.assert_close(walked(shown), [11.51, 11.91, 12.31])
        with patch.object(footsteps, "footfalls", return_value=[0.5, 1.5]):
            self.assertEqual(walked(shown), [11.5])

    def test_it_walks_in_the_outfit_that_it_wears(self) -> None:
        made = scenery(character(ACROSS))
        worn = next(reversed(DUMMY.wardrobe.outfits))
        made.roles[0] = replace(made.roles[0], outfit=worn)
        self.assertNotEqual(worn, "plain")
        with patch.object(direct, "read_surface", wraps=read_surface) as read:
            walked(made)
        read.assert_called_once_with(DUMMY, worn)


class WriteTest(RehearseTest):
    def written(self, *scenes: dict[str, Any]) -> str:
        document = self.project().model_dump(mode="json")
        document["scenes"] = list(scenes)
        project = Project.model_validate(document)
        actors = cast(project, self.stores.characters)
        worlds = surround.worlds(project, self.stores.environments)
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            laid = layout(project, guessed(project))
            write(sceneries(project, laid, actors, worlds), work)
            return (work / "steps.json").read_text(encoding="utf-8")

    def test_the_walk_is_planned_for_the_scene_and_the_shape_of_the_picture(self) -> None:
        with patch.object(footsteps, "walked", return_value=[0.123456]) as planned:
            written = self.written({"id": "title", "min_duration": 1})
        self.assertEqual(json.loads(written), {"title": [0.1235]})
        planned.assert_called_once()
        video, made = self.project().format, planned.call_args.args[0]
        self.assertEqual(made.space.aspect, video.width / video.height)
        self.assertEqual(made.scene.id, "title")

    def test_the_steps_of_every_scene_are_written_in_seconds_of_the_video(self) -> None:
        written = self.written(
            {"id": "title", "min_duration": 1},
            {
                "id": "meadow",
                "environment": "meadow@v1",
                "min_duration": 3,
                "elements": [doll({"go": "well"}, place="gate")],
            },
            {"id": "field", "min_duration": 2, "elements": [doll(ACROSS)]},
        )
        expected: dict[str, list[float]] = {
            "title": [],
            "meadow": [1.51, 1.91, 2.31, 2.71, 3.11, 3.51, 3.91],
            "field": [4.51, 4.91, 5.31, 5.71],
        }
        self.assertEqual(written, json.dumps(expected, indent=2) + "\n")
