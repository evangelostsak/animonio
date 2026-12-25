import tempfile
import unittest
from pathlib import Path
from typing import Any

from animonio.character.figure.files import Figure
from animonio.character.freeze import freeze
from animonio.character.load import Character
from animonio.character.load import load as load_character
from animonio.spec.models import Project
from animonio.stages.compose.acting.casting import cast, problems, unfrozen
from tests.unit.character.samples.drawings import EVERY_LAYER, definition, write_character
from tests.unit.generation.puppet.puppets import write_puppet
from tests.unit.pipeline.documents import minimal
from tests.unit.stages.compose.acting.roles import DUMMY, character
from tests.unit.stages.compose.studio import write_dummy

ACTIONS = "celebrate, idle, jump, point, run, sit, walk, wave"


class CastingTest(unittest.TestCase):
    store: Path
    actors: dict[str, Character | Figure]

    @classmethod
    def setUpClass(cls) -> None:
        workspace = tempfile.TemporaryDirectory()
        cls.addClassCleanup(workspace.cleanup)
        cls.store = Path(workspace.name)
        write_character(cls.store, "max", definition(), EVERY_LAYER)
        freeze(load_character(cls.store, "max"))
        freeze(write_dummy(cls.store))
        write_puppet(cls.store, "ada")
        cls.actors = {
            "doll": DUMMY,
            "max": load_character(cls.store, "max"),
            "ada": load_character(cls.store, "ada"),
        }

    def project(self, *elements: dict[str, Any], **characters: dict[str, Any]) -> Project:
        document = minimal()
        document["characters"] = {
            name: {"ref": f"{name}@v1", "voice": "narrator"} | characters.get(name, {})
            for name in ("doll", "max", "ada")
        }
        document["scenes"][0]["elements"] = list(elements)
        return Project.model_validate(document)

    def found(self, *elements: dict[str, Any], **characters: dict[str, Any]) -> list[str]:
        project = self.project(*elements, **characters)
        shown = {element["character"] for element in elements if "character" in element}
        actors = {name: actor for name, actor in self.actors.items() if name in shown}
        return [str(problem) for problem in problems(project, actors)]


class StoreTest(CastingTest):
    def test_every_version_a_project_names_has_to_be_frozen_as_it_is(self) -> None:
        refs = {"doll": {"ref": "dummy@v1"}, "ada": {"ref": "max@v7"}}
        self.assertEqual(
            [str(problem) for problem in unfrozen(self.project(**refs), self.store)],
            [f"{self.store}/max/v7: is missing, so max@v7 is not frozen"],
        )
        refs["ada"] = {"ref": "max@v1"}
        self.assertEqual(unfrozen(self.project(**refs), self.store), [])

    def test_only_the_characters_that_a_scene_shows_are_loaded(self) -> None:
        refs = {"doll": {"ref": "dummy@v1"}, "ada": {"ref": "ada@v7"}}
        text = {"type": "text", "text": "Hi"}
        shown = [character(character=name) for name in ("max", "doll", "max")]
        actors = cast(self.project(text, *shown, **refs), self.store)
        self.assertEqual(list(actors), ["doll", "max"])
        self.assertEqual([actor.id for actor in actors.values()], ["dummy", "max"])


class FigureTest(CastingTest):
    def doll(self, *acts: dict[str, Any], **fields: object) -> list[str]:
        return self.found(
            {"type": "text", "text": "Hi"}, character(*acts, character="doll", **fields)
        )

    def test_a_3d_character_does_everything_it_can(self) -> None:
        acts: list[dict[str, Any]] = [
            {"action": "walk", "go": {"x": 1}},
            {"action": "run", "go": {"x": 1}},
            {"go": {"x": 1}},
            {"action": "wave", "expression": "happy", "hands": {"left": "open", "right": None}},
            {"expression": "neutral"},
        ]
        self.assertEqual(self.doll(*acts, x=2, depth=3), [])

    def test_every_unknown_action_expression_and_hand_shape_is_named_with_its_path(self) -> None:
        self.assertEqual(
            self.doll(
                {"action": "wave"},
                {
                    "action": "dance",
                    "expression": "angry",
                    "hands": {"left": "fist", "right": "claw"},
                },
            ),
            [
                (
                    "scenes[0].elements[1].acts[1].action: unknown action 'dance', "
                    f"expected one of: {ACTIONS}"
                ),
                (
                    "scenes[0].elements[1].acts[1].expression: unknown expression 'angry', "
                    "expected one of: afraid, determined, happy, neutral, sad, surprised"
                ),
                (
                    "scenes[0].elements[1].acts[1].hands.left: unknown hand shape 'fist', "
                    "expected one of: gripping, open, pointing, relaxed"
                ),
                (
                    "scenes[0].elements[1].acts[1].hands.right: unknown hand shape 'claw', "
                    "expected one of: gripping, open, pointing, relaxed"
                ),
            ],
        )

    def test_walking_needs_a_place_and_only_walking_goes_there(self) -> None:
        place = {"x": 1}
        self.assertEqual(
            self.doll({"action": "walk"}, {"action": "run"}, {"action": "sit", "go": place}),
            [
                "scenes[0].elements[1].acts[0].go: is required with walk",
                "scenes[0].elements[1].acts[1].go: is required with run",
                (
                    "scenes[0].elements[1].acts[2].action: 'sit' goes nowhere, "
                    "expected one of: run, walk"
                ),
            ],
        )
        self.assertEqual(len(self.doll({"action": "dance", "go": place})), 1)

    def test_a_3d_character_has_no_poses_and_no_turns_and_stands_on_the_ground(self) -> None:
        for field, value in (
            ("pose", "wave"),
            ("poses", {"l01": "wave"}),
            ("turn", {"head_yaw": 5}),
            ("turns", {"l01": {}}),
        ):
            with self.subTest(field=field):
                message = f"doll@v1 is a 3D character, which has no {field}"
                self.assertEqual(
                    self.doll(**{field: value}), [f"scenes[0].elements[1].{field}: {message}"]
                )
        message = "doll@v1 is a 3D character, which stands on the ground"
        self.assertEqual(self.doll(y=0.6), [f"scenes[0].elements[1].y: {message}"])

    def test_a_3d_character_wears_the_outfits_it_has(self) -> None:
        shown = character(character="doll")
        self.assertEqual(self.found(shown, doll={"outfit": "winter"}), [])
        listed = ", ".join(sorted(DUMMY.wardrobe.outfits))
        self.assertEqual(
            self.found(shown, doll={"outfit": "gala"}),
            [f"characters.doll.outfit: unknown outfit 'gala', expected one of: {listed}"],
        )

    def test_the_outfits_of_all_characters_are_checked(self) -> None:
        wrong = {"outfit": "gala"}
        project = self.project(character(character="doll"), doll=wrong, max=wrong)
        actors = {"max": self.actors["max"], "doll": self.actors["doll"]}
        self.assertEqual(
            [str(problem).partition(":")[0] for problem in problems(project, actors)],
            ["characters.max.outfit", "characters.doll.outfit"],
        )


class FlatTest(CastingTest):
    def test_the_other_kinds_have_no_depth_no_acts_and_no_outfits(self) -> None:
        for name, kind in (("max", "recipe"), ("ada", "puppet")):
            with self.subTest(kind=kind):
                self.assertEqual(self.found(character(character=name, x=0, y=1)), [])
                self.assertEqual(self.found(character(character=name, x=1)), [])
                shown = character({"look": "viewer"}, character=name, depth=1, x=1.1)
                only = f"{name}@v1 is a {kind} character, and only a 3D character has"
                self.assertEqual(
                    self.found(shown, **{name: {"outfit": "winter"}}),
                    [
                        (
                            f"characters.{name}.outfit: {name}@v1 is a {kind} character, "
                            "and only a 3D character wears outfits"
                        ),
                        f"scenes[0].elements[0].depth: {only} depth",
                        f"scenes[0].elements[0].acts: {only} acts",
                        (
                            "scenes[0].elements[0].x: must be from 0 to 1, "
                            f"as {name}@v1 is a {kind} character"
                        ),
                    ],
                )
        self.assertEqual(len(self.found(character(character="max", x=-0.1))), 1)
        only = "max@v1 is a recipe character, and only a 3D character has"
        for field, value in (("across", 0), ("place", "gate")):
            with self.subTest(field=field):
                self.assertEqual(
                    self.found(character(character="max", **{field: value})),
                    [f"scenes[0].elements[0].{field}: {only} {field}"],
                )

    def test_a_character_of_pictures_has_the_poses_it_was_drawn_in(self) -> None:
        shown = character(character="max", pose="wave", poses={"l01": "wave", "l02": None})
        self.assertEqual(self.found(shown), [])
        shown = character(character="max", pose="jump", poses={"l01": "fly"})
        self.assertEqual(
            self.found(shown),
            [
                "scenes[0].elements[0].pose: max@v1 has no pose 'jump'",
                "scenes[0].elements[0].poses.l01: max@v1 has no pose 'fly'",
            ],
        )

    def test_only_a_puppet_turns(self) -> None:
        turned = {"turn": {"head_yaw": 5}, "turns": {"l01": {}}}
        self.assertEqual(self.found(character(character="ada", **turned)), [])
        message = "max@v1 is a recipe character, and only a puppet turns"
        self.assertEqual(
            self.found(character(character="max", **turned)),
            [f"scenes[0].elements[0].turn: {message}", f"scenes[0].elements[0].turns: {message}"],
        )

    def test_a_puppet_turns_instead_of_switching_poses(self) -> None:
        message = "ada@v1 is a puppet, which turns instead of switching poses"
        self.assertEqual(
            self.found(character(character="ada", pose="wave", poses={"l01": None})),
            [f"scenes[0].elements[0].pose: {message}", f"scenes[0].elements[0].poses: {message}"],
        )
