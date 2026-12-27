import json
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Any
from unittest import mock

from animonio.spec.problems import SpecError
from animonio.stages.compose.acting.direct import Scenery
from animonio.stages.compose.acting.lively.life import Deed
from animonio.stages.compose.acting.lively.told import ACTING, lines, told, write
from animonio.stages.compose.acting.rehearse import guessed
from animonio.stages.timeline.layout import layout
from tests.unit.character.figure.action.test_rig import CloseTest
from tests.unit.stages.compose.acting.lively.roles import character, scenery
from tests.unit.stages.compose.acting.test_rehearse import RehearseTest, doll

DEEDS = {
    0: [
        Deed(0.123, 1.234, "looks around", None),
        Deed(2.5, 0.5, "plays shift-weight", None),
    ],
    1: [Deed(1.5, 1.118, "looks surprised", "sound bang")],
}
EXPECTED = [
    {"character": "max", "at": 10.12, "seconds": 1.23, "does": "looks around", "because": None},
    {
        "character": "max",
        "at": 12.5,
        "seconds": 0.5,
        "does": "plays shift-weight",
        "because": None,
    },
    {
        "character": "ann",
        "at": 12.5,
        "seconds": 1.12,
        "does": "looks surprised",
        "because": "sound bang",
    },
]


class LinesTest(RehearseTest):
    def listed(self, *elements: dict[str, Any], **scene: Any) -> list[str]:
        project = self.project(*elements, **scene)
        with tempfile.TemporaryDirectory() as folder:
            laid = asdict(layout(project, guessed(project)))
            (Path(folder) / "timeline.json").write_text(json.dumps(laid), encoding="utf-8")
            return lines(project, self.stores, Path(folder))

    def test_a_character_in_an_environment_is_listed_as_well(self) -> None:
        elements = (
            doll({"go": "well"}, place="gate"),
            doll({"face": "left"}, id="ann", place="well"),
        )
        alive = [element | {"lively": 1} for element in elements]
        found = self.listed(*alive, sounds=[{"asset": "bark", "after": 2, "gain": 1}])
        self.assertRegex(
            "\n".join(found),
            r"(?m)^walk, 3\.\d\d s: ann looks surprised for 1\.62 s because sound bark$",
        )
        self.assertEqual(self.listed(*elements), [])

    def test_a_place_that_the_environment_lacks_is_reported(self) -> None:
        with self.assertRaises(SpecError) as caught:
            self.listed(doll({"go": "moon"}, place="gate"))
        self.assertEqual(len(caught.exception.problems), 1)
        self.assertIn("'moon'", str(caught.exception.problems[0]))


class ToldTest(CloseTest):
    def setUp(self) -> None:
        self.made = scenery(character(), character(id="ann"), windows={1: (110, 160)})
        patch = mock.patch.object(Scenery, "deeds", side_effect=DEEDS.__getitem__)
        patch.start()
        self.addCleanup(patch.stop)

    def test_everything_is_told_in_the_order_of_time_and_in_seconds_of_the_video(self) -> None:
        empty = scenery()
        self.assertEqual(told({"walk": self.made, "end": empty}), {"walk": EXPECTED, "end": []})

    def test_the_work_directory_receives_it(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            write({"walk": self.made}, Path(folder))
            text = (Path(folder) / ACTING).read_text(encoding="utf-8")
        self.assertEqual(ACTING, "acting.json")
        self.assertEqual(json.loads(text), {"walk": EXPECTED})
        self.assertTrue(text.startswith('{\n  "walk": [\n    {'))
        self.assertTrue(text.endswith("}\n"))
