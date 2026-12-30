import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any

import yaml

from animonio.character.figure.contract import FOUR_LEGGED, SKELETONS, TWO_LEGGED
from animonio.character.figure.files import Figure
from animonio.character.freeze import freeze
from animonio.character.load import Character
from animonio.character.load import load as load_character
from animonio.spec.models import CharacterElement, Project
from animonio.stages.compose.acting.casting import cast, dressed, owned, problems, unfrozen
from animonio.stages.compose.acting.lively.files import Library
from tests.repository import ROOT
from tests.unit.character.samples.drawings import EVERY_LAYER, definition, write_character
from tests.unit.generation.puppet.puppets import write_puppet
from tests.unit.pipeline.documents import minimal
from tests.unit.stages.compose.acting.lively.roles import DOG, DUMMY, LIBRARY, character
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
            "rex": DOG,
        }

    def project(self, *elements: dict[str, Any], **characters: dict[str, Any]) -> Project:
        document = minimal()
        document["characters"] = {
            name: {"ref": f"{name}@v1", "voice": "narrator"} | characters.get(name, {})
            for name in ("doll", "max", "ada", *(["rex"] if "rex" in str(elements) else []))
        }
        document["scenes"][0]["elements"] = list(elements)
        return Project.model_validate(document)

    def found(self, *elements: dict[str, Any], **characters: dict[str, Any]) -> list[str]:
        project = self.project(*elements, **characters)
        shown = {element["character"] for element in elements if "character" in element}
        actors = {name: actor for name, actor in self.actors.items() if name in shown}
        return [str(problem) for problem in problems(project, actors, LIBRARY)]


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
                    "expected an action with a speed, such as walk"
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

    def test_every_unknown_accessory_and_thing_is_named_with_its_path(self) -> None:
        clothes = {"outfit": "gala", "accessories": ["hat", "bow"]}
        shown = character(
            {"hands": {"left": "open", "right": "relaxed"}},
            character="doll",
            y=0.2,
            holds={"left": "flag", "right": "kite"},
            **clothes,
        )
        outfit = "unknown outfit 'gala', expected one of: plain, winter"
        bow = "unknown accessory 'bow', expected one of: hat"
        at = "scenes[0].elements[0]"
        self.assertEqual(
            self.found(shown, doll=clothes),
            [
                f"characters.doll.outfit: {outfit}",
                f"characters.doll.accessories[1]: {bow}",
                f"{at}.outfit: {outfit}",
                f"{at}.accessories[1]: {bow}",
                f"{at}.y: doll@v1 is a 3D character, which stands on the ground",
                f"{at}.holds.right: unknown thing 'kite', expected one of: flag",
                f"{at}.acts[0].hands.left: the left hand holds 'flag' for the whole scene",
                f"{at}.acts[0].hands.right: the right hand holds 'kite' for the whole scene",
            ],
        )

    def test_the_other_hand_stays_free(self) -> None:
        act = {"hands": {"left": "open"}}
        self.assertEqual(self.doll(act, holds={"right": "flag"}, accessories=["hat"]), [])

    def test_a_scene_changes_what_the_project_has_it_wear(self) -> None:
        plain, winter = DUMMY.wardrobe.worn("plain", []), DUMMY.wardrobe.worn("winter", [])
        hat = {"hat"}
        for project, scene, expected in (
            ({}, {}, plain),
            ({"outfit": "winter"}, {}, winter | hat),
            ({"outfit": "winter"}, {"outfit": "plain"}, plain),
            ({}, {"outfit": "winter"}, winter | hat),
            ({"accessories": ["hat"]}, {}, plain | hat),
            ({"accessories": ["hat"]}, {"accessories": []}, plain),
            ({"outfit": "winter", "accessories": []}, {}, winter),
            ({"outfit": "winter", "accessories": []}, {"accessories": ["hat"]}, winter | hat),
            ({"accessories": []}, {"outfit": "winter"}, winter),
        ):
            with self.subTest(project=project, scene=scene):
                made = self.project(character(character="doll", **scene), doll=project)
                element = made.scenes[0].elements[0]
                if not isinstance(element, CharacterElement):
                    self.fail("the element is no character")
                self.assertEqual(dressed(made, element, DUMMY), expected)

    def test_the_outfits_of_all_characters_are_checked(self) -> None:
        wrong = {"outfit": "gala"}
        project = self.project(character(character="doll"), doll=wrong, max=wrong)
        actors = {"max": self.actors["max"], "doll": self.actors["doll"]}
        self.assertEqual(
            [str(problem).partition(":")[0] for problem in problems(project, actors, LIBRARY)],
            ["characters.max.outfit", "characters.doll.outfit"],
        )


class CompanionTest(CastingTest):
    AT = "scenes[0].elements[0].acts"

    def rex(self, *acts: dict[str, Any], **fields: object) -> list[str]:
        shown = (character(*acts, character="rex", **fields), character(character="doll", id="ann"))
        return self.found(*shown, character(character="max", id="flat"))

    def test_a_companion_does_everything_it_can(self) -> None:
        acts: list[dict[str, Any]] = [
            {"action": "trot", "go": {"x": 1}},
            {"action": "give-paw", "expression": "panting", "sound": "bark"},
            {"follow": {"who": "ann", "distance": 1}},
            {"sound": "whine", "look": "ann"},
        ]
        self.assertEqual(self.rex(*acts, across=2), [])

    def test_an_action_is_made_for_one_kind_of_character(self) -> None:
        listed = ", ".join(sorted(LIBRARY.actions.files[FOUR_LEGGED]))
        self.assertEqual(
            self.rex({"action": "wave"}, {"action": "dance"}, {"action": "trot"}),
            [
                (
                    f"{self.AT}[0].action: 'wave' is made for a two-legged character, "
                    "and rex@v1 is four-legged"
                ),
                f"{self.AT}[1].action: unknown action 'dance', expected one of: {listed}",
                f"{self.AT}[2].go: is required with trot",
            ],
        )
        self.assertEqual(
            self.found(character({"action": "bark"}, character="doll")),
            [
                (
                    f"{self.AT}[0].action: 'bark' is made for a four-legged character, "
                    "and doll@v1 is two-legged"
                )
            ],
        )
        self.assertEqual(
            self.rex({"action": "dig", "go": {"x": 1}}),
            [
                (
                    f"{self.AT}[0].action: 'dig' goes nowhere, "
                    "expected an action with a speed, such as walk"
                )
            ],
        )

    def test_a_companion_has_no_hands_and_makes_only_its_own_sounds(self) -> None:
        self.assertEqual(
            self.rex({"hands": {"left": "open"}}, {"sound": "meow"}),
            [
                f"{self.AT}[0].hands: rex@v1 is four-legged, which has no hands",
                f"{self.AT}[1].sound: unknown sound 'meow', expected one of: bark, howl, whine",
            ],
        )

    def test_only_a_companion_follows_and_only_a_3d_character_leads(self) -> None:
        follow = {"follow": {"who": "ann", "distance": 1}}
        self.assertEqual(
            self.found(character(follow, character="doll"), character(character="doll", id="ann")),
            [
                (
                    f"{self.AT}[0].follow: doll@v1 is two-legged, "
                    "and only a four-legged character follows somebody"
                )
            ],
        )
        self.assertEqual(
            self.rex(follow, {"follow": {"who": "flat", "distance": 1}}),
            [f"{self.AT}[1].follow.who: 'flat' is not a 3D character"],
        )


class SituationTest(CastingTest):
    def situated(self, *settings: dict[str, Any]) -> list[str]:
        shown = ({"type": "text", "text": "Hi", "id": "sign"}, character(character="max"))
        document = self.project(*shown, character(character="doll")).model_dump()
        document["scenes"][0]["situations"] = list(settings)
        actors = {name: self.actors[name] for name in ("doll", "max")}
        return [str(one) for one in problems(Project.model_validate(document), actors, LIBRARY)]

    def test_a_scene_names_situations_and_who_is_in_them(self) -> None:
        self.assertEqual(
            self.situated({"holds": ["cold", "dark"]}, {"holds": ["steep"], "who": ["doll"]}), []
        )

    def test_unknown_situations_and_whoever_cannot_be_in_one_are_named(self) -> None:
        known = "calm, cold, dark, joyful, steep, tired, unwell"
        self.assertEqual(
            self.situated(
                {"holds": ["cold"], "who": ["doll", "sign", "max"]}, {"holds": ["calm", "bored"]}
            ),
            [
                (
                    "scenes[0].situations[1].holds[1]: unknown situation 'bored', "
                    f"expected one of: {known}"
                ),
                "scenes[0].situations[0].who[1]: 'sign' is not a 3D character",
                "scenes[0].situations[0].who[2]: 'max' is not a 3D character",
            ],
        )
        self.assertEqual(
            [
                problem.partition(":")[0]
                for problem in self.situated({"holds": ["bored", "lost"]}, {"holds": ["shy"]})
            ],
            [
                "scenes[0].situations[0].holds[0]",
                "scenes[0].situations[0].holds[1]",
                "scenes[0].situations[1].holds[0]",
            ],
        )


class OwnedTest(CastingTest):
    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        for kind in SKELETONS:
            for name in ("shy", "bold"):
                self.write("situations", kind, name, LIBRARY.situations.files[kind]["cold"])
            for name in ("skip", "hop"):
                self.write("actions", kind, name, LIBRARY.actions.files[kind]["walk"])
        self.library = Library(self.directory)

    def write(self, folder: str, kind: str, name: str, source: Path) -> None:
        path = self.directory / folder / kind / f"{name}.yml"
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, path)

    def shown(
        self, *elements: dict[str, Any], situations: tuple[dict[str, Any], ...] = ()
    ) -> list[str]:
        document = self.project(*elements).model_dump()
        document["scenes"][0]["situations"] = list(situations)
        project = Project.model_validate(document)
        actors = {name: self.actors[name] for name in project.characters}
        self.assertEqual(problems(project, actors, self.library), [])
        return [
            str(path.relative_to(self.directory).with_suffix(""))
            for path in owned(project, actors, self.library)
        ]

    def test_an_own_action_is_named_like_one_of_the_library(self) -> None:
        skip = {"action": "skip", "go": {"x": 1}}
        doll, rex = character(skip, character="doll"), character(skip, character="rex")
        still = character({"look": "viewer"}, {"action": "wave"}, character="doll")
        self.assertEqual(self.shown(doll), ["actions/two-legged/skip"])
        self.assertEqual(self.shown(rex), ["actions/four-legged/skip"])
        self.assertEqual(
            self.shown(doll, still, rex, character(character="max")),
            ["actions/four-legged/skip", "actions/two-legged/skip"],
        )
        self.assertEqual(self.shown(still), [])

    def test_the_own_actions_of_every_scene_count(self) -> None:
        document = self.project().model_dump()
        (scene,) = document["scenes"]
        document["scenes"] = [
            scene
            | {
                "id": action,
                "lines": [line | {"id": f"{action}-{line['id']}"} for line in scene["lines"]],
                "elements": [character({"action": action, "go": {"x": 1}}, character="doll")],
            }
            for action in ("skip", "hop")
        ]
        found = owned(Project.model_validate(document), self.actors, self.library)
        self.assertEqual([path.stem for path in found], ["hop", "skip"])

    def test_a_slow_own_action_goes_somewhere_too(self) -> None:
        path = self.directory / "actions" / TWO_LEGGED / "creep.yml"
        walk = yaml.safe_load(LIBRARY.actions.files[TWO_LEGGED]["walk"].read_text("utf-8"))
        path.write_text(yaml.safe_dump(walk | {"speed": 0.5}), encoding="utf-8")
        creep = character({"action": "creep", "go": {"x": 1}}, character="doll")
        self.assertEqual(self.shown(creep), ["actions/two-legged/creep"])

    def test_an_own_situation_counts_for_the_legs_of_everybody_in_it(self) -> None:
        both = (character(character="doll", id="ann"), character(character="rex", id="pet"))
        for who, legs in (
            (["ann"], [TWO_LEGGED]),
            (["pet"], [FOUR_LEGGED]),
            ([], [FOUR_LEGGED, TWO_LEGGED]),
        ):
            with self.subTest(who=who):
                self.assertEqual(
                    self.shown(*both, situations=({"holds": ["shy"], "who": who},)),
                    [f"situations/{kind}/shy" for kind in legs],
                )
        self.assertEqual(self.shown(*both, situations=({"holds": ["cold"]},)), [])

    def test_the_situation_of_whoever_is_followed_counts_for_the_companion(self) -> None:
        follow = {"follow": {"who": "ann", "distance": 1}}
        shown = (
            character(character="doll", id="ann"),
            character(character="doll", id="ben"),
            character(follow, character="rex", id="pet"),
        )
        self.assertEqual(
            self.shown(
                *shown,
                situations=(
                    {"holds": ["shy"], "who": ["ann"]},
                    {"holds": ["bold"], "who": ["ben"]},
                ),
            ),
            [
                "situations/two-legged/bold",
                "situations/four-legged/shy",
                "situations/two-legged/shy",
            ],
        )

    def test_a_situation_needs_a_file_for_the_legs_of_everybody_in_it(self) -> None:
        shown = (character(character="doll", id="ann"), character(character="rex", id="pet"))
        document = self.project(*shown).model_dump()
        for who, missing in ((["ann"], False), (["ann", "pet"], True), ([], True)):
            with self.subTest(who=who):
                document["scenes"][0]["situations"] = [{"holds": ["cold", "proud"], "who": who}]
                found = problems(
                    Project.model_validate(document), self.actors, Library(ROOT / "examples")
                )
                self.assertEqual(
                    [str(one) for one in found],
                    [
                        (
                            "scenes[0].situations[0].holds[1]: 'proud' has no file for a "
                            "four-legged character such as 'pet': write one, or name in who "
                            "everybody that it is for"
                        )
                    ]
                    * missing,
                )


class FlatTest(CastingTest):
    def test_the_other_kinds_have_no_depth_no_acts_and_no_outfits(self) -> None:
        for name, kind in (("max", "recipe"), ("ada", "puppet")):
            with self.subTest(kind=kind):
                self.assertEqual(self.found(character(character=name, x=0, y=1)), [])
                self.assertEqual(self.found(character(character=name, x=1)), [])
                shown = character(
                    {"look": "viewer"},
                    character=name,
                    depth=1,
                    x=1.1,
                    outfit="winter",
                    accessories=[],
                    holds={"left": "flag"},
                )
                only = f"{name}@v1 is a {kind} character, and only a 3D character has"
                self.assertEqual(
                    self.found(shown, **{name: {"outfit": "winter", "accessories": ["hat"]}}),
                    [
                        f"characters.{name}.outfit: {only} outfit",
                        f"characters.{name}.accessories: {only} accessories",
                        f"scenes[0].elements[0].outfit: {only} outfit",
                        f"scenes[0].elements[0].accessories: {only} accessories",
                        f"scenes[0].elements[0].depth: {only} depth",
                        f"scenes[0].elements[0].holds: {only} holds",
                        f"scenes[0].elements[0].acts: {only} acts",
                        (
                            "scenes[0].elements[0].x: must be from 0 to 1, "
                            f"as {name}@v1 is a {kind} character"
                        ),
                    ],
                )
        self.assertEqual(len(self.found(character(character="max", x=-0.1))), 1)
        only = "max@v1 is a recipe character, and only a 3D character has"
        for field, value in (("across", 0), ("place", "gate"), ("lively", 0.5)):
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
