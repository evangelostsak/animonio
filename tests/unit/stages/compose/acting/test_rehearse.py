import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any

from animonio.character.freeze import freeze
from animonio.character.load import load as load_character
from animonio.spec.models import CharacterElement, Project
from animonio.stages.compose.acting import casting
from animonio.stages.compose.acting.camera import Filmed, check, path
from animonio.stages.compose.acting.direct import Scenery
from animonio.stages.compose.acting.lively.files import Library
from animonio.stages.compose.acting.lively.life import life
from animonio.stages.compose.acting.rehearse import (
    gathered,
    guessed,
    owned,
    problems,
    rehearsed,
    sceneries,
    settled,
    shortened,
    unfrozen,
)
from animonio.stages.compose.acting.space import Space
from animonio.stages.compose.acting.stage import play
from animonio.stages.compose.inputs import Stores
from animonio.stages.compose.schedule import schedule
from animonio.stages.timeline.layout import layout
from tests.repository import ROOT
from tests.unit.character.figure.action.test_rig import CloseTest
from tests.unit.character.samples.drawings import EVERY_LAYER, definition, write_character
from tests.unit.environment.worlds import frozen_world
from tests.unit.pipeline.documents import minimal
from tests.unit.stages.compose.acting.lively.roles import LIBRARY, character
from tests.unit.stages.compose.studio import write_dummy

TEXT = {"type": "text", "text": "Hi", "id": "title"}
LINES = [
    {"id": "l01", "voice": "narrator", "text": "x" * 28},
    {"id": "l02", "voice": "narrator", "text": "y" * 7},
]


def doll(*acts: dict[str, Any], **fields: object) -> dict[str, Any]:
    return character(*acts, character="doll", lively=0, **fields)


class RehearseTest(CloseTest):
    stores: Stores

    @classmethod
    def setUpClass(cls) -> None:
        workspace = tempfile.TemporaryDirectory()
        cls.addClassCleanup(workspace.cleanup)
        root = Path(workspace.name)
        cls.stores = Stores(root / "characters", root / "environments", LIBRARY)
        write_character(cls.stores.characters, "max", definition(), EVERY_LAYER)
        freeze(load_character(cls.stores.characters, "max"))
        freeze(write_dummy(cls.stores.characters))
        frozen_world(cls.stores.environments, "meadow")

    def project(self, *elements: dict[str, Any], **scene: Any) -> Project:
        document = minimal()
        document["characters"] = {
            "doll": {"ref": "dummy@v1", "voice": "narrator"},
            "max": {"ref": "max@v1", "voice": "narrator"},
        }
        document["format"]["fps"] = 10
        document["scenes"] = [
            {"id": "before", "min_duration": 1},
            {"id": "walk", "environment": "meadow@v1", "elements": list(elements), "lines": LINES}
            | scene,
        ]
        return Project.model_validate(document)

    def found(self, *elements: dict[str, Any], **scene: Any) -> list[str]:
        return [str(one) for one in problems(self.project(*elements, **scene), self.stores)]


class StoreTest(RehearseTest):
    def test_characters_and_environments_have_to_be_frozen(self) -> None:
        self.assertEqual(unfrozen(self.project(), self.stores), [])
        project = self.project(environment="meadow@v3")
        project.characters["doll"] = project.characters["doll"].model_copy(
            update={"ref": "dummy@v4"}
        )
        self.assertEqual(
            [str(problem) for problem in unfrozen(project, self.stores)],
            [
                f"{self.stores.characters}/dummy/v4: is missing, so dummy@v4 is not frozen",
                f"{self.stores.environments}/meadow/v3: is missing, so meadow@v3 is not frozen",
            ],
        )


class SettledTest(RehearseTest):
    def test_a_scene_that_asks_for_what_there_is_has_no_problems(self) -> None:
        elements = (
            TEXT,
            doll({"go": "well", "look": "oak"}, {"after": 1, "face": "title"}, place="gate"),
            character(character="max", id="friend"),
        )
        camera = [{"show": ["doll", "gate", "oak"]}, {"after": 1, "show": ["mill"]}]
        self.assertEqual(self.found(*elements, camera=camera), [])

    def test_everything_that_a_character_cannot_do_comes_first(self) -> None:
        project = self.project(doll({"action": "dance", "go": "moon"}))
        ensemble = gathered(project, self.stores)
        found = [str(problem) for problem in settled(project, ensemble)]
        first = casting.problems(project, ensemble.actors, LIBRARY)
        self.assertEqual(found[:1], [str(one) for one in first])
        self.assertEqual(
            found[1:],
            ["scenes[1].elements[0].acts[0].go: unknown name 'moon', expected one of: gate, well"],
        )
        self.assertEqual([str(one) for one in problems(project, self.stores)], found)

    def test_the_camera_shows_only_3d_characters_places_and_things(self) -> None:
        elements = (TEXT, doll(), character(character="max"))
        camera = [{"show": ["doll"]}, {"show": ["gate", "title", "max", "oak"]}]
        self.assertEqual(
            self.found(*elements, camera=camera),
            [
                "scenes[1].camera[1].show[1]: 'title' is not a 3D character",
                "scenes[1].camera[1].show[2]: 'max' is not a 3D character",
            ],
        )

    def test_a_scene_without_a_3d_character_says_what_every_shot_shows(self) -> None:
        message = "scenes[1].camera: the scene has no 3D character, so every shot needs show"
        for camera, expected in (
            ([], []),
            ([{"show": ["oak"]}], []),
            ([{"show": ["oak"]}, {"after": 1}], [message]),
        ):
            with self.subTest(camera=camera):
                self.assertEqual(self.found(TEXT, camera=camera), expected)

    def test_scenes_without_an_environment_are_left_alone(self) -> None:
        self.assertEqual(self.found(doll(x=2), environment=None), [])

    def test_the_files_of_the_workspace_are_known_and_named(self) -> None:
        examples = ROOT / "examples"
        stores = replace(self.stores, library=Library(examples))
        project = self.project(doll({"action": "shrug"}), situations=[{"holds": ["proud"]}])
        self.assertEqual(len(problems(project, self.stores)), 2)
        self.assertEqual(problems(project, stores), [])
        self.assertEqual(
            owned(project, stores),
            [
                examples / "actions/two-legged/shrug.yml",
                examples / "situations/two-legged/proud.yml",
                examples / "movements/two-legged/nod.yml",
            ],
        )
        self.assertEqual(owned(self.project(doll({"action": "wave"})), stores), [])


class GuessTest(RehearseTest):
    def test_a_line_takes_as_long_as_its_text(self) -> None:
        self.assertEqual(guessed(self.project()), {"l01": 2, "l02": 0.5})

    def test_what_comes_after_a_guessed_end_is_left_out(self) -> None:
        empty = self.project()
        timed = layout(empty, guessed(empty)).scenes[1]
        late = (timed.lines[0].end - timed.start) / 10
        elements = (
            TEXT,
            doll(
                {"after": 1, "action": "wave"},
                {"after": late, "action": "sit"},
                {"line": "l02", "action": "jump"},
                until_line="l01",
            ),
            doll({"after": late, "action": "sit"}, id="twin"),
        )
        end = (timed.end - timed.start) / 10
        camera = [{"after": end}, {"after": 1}, {"line": "l02", "after": 9}, {"line": "l02"}]
        settings = [{"after": end - 0.1, "holds": ["cold"]}, {"after": end, "holds": ["dark"]}]
        scene = self.project(*elements, camera=camera, situations=settings).scenes[1]
        found = shortened(scene, timed, 10)
        self.assertEqual([setting.holds for setting in found.situations], [["cold"]])
        acts = [
            [act.action for act in element.acts]
            for element in found.elements
            if isinstance(element, CharacterElement)
        ]
        self.assertEqual(acts, [["wave"], ["sit"]])
        self.assertEqual(
            [(shot.line, shot.after) for shot in found.camera], [(None, 1), ("l02", 0)]
        )
        self.assertEqual(found.elements[0], scene.elements[0])

    def test_the_3d_characters_do_everything_but_speak(self) -> None:
        elements = (
            TEXT,
            character(character="max"),
            doll({"action": "wave"}, from_line="l02"),
        )
        project = self.project(*elements)
        project.characters["doll"] = project.characters["doll"].model_copy(
            update={"outfit": "winter"}
        )
        timed = layout(project, guessed(project)).scenes[1]
        ensemble = gathered(project, self.stores)
        roles = rehearsed(project, project.scenes[1], timed, ensemble)
        self.assertEqual(list(roles), [2])
        role, shown = roles[2], (timed.lines[1].start, timed.end)
        self.assertEqual(
            (role.element, role.figure, role.library),
            (project.scenes[1].elements[2], ensemble.actors["doll"], LIBRARY),
        )
        self.assertEqual((role.window, role.fps), (shown, 10))
        self.assertEqual(role.groups, role.figure.wardrobe.worn("winter", None))
        self.assertEqual([one.act.action for one in role.begun], ["wave"])
        self.assertEqual(role.lines, ())
        self.assertEqual(role.timing, schedule(project.seed, "element-walk-2", *shown, 10))

    def test_a_character_without_an_outfit_wears_its_first(self) -> None:
        project = self.project(doll())
        timed = layout(project, guessed(project)).scenes[1]
        roles = rehearsed(project, project.scenes[1], timed, gathered(project, self.stores))
        self.assertEqual(roles[0].groups, roles[0].figure.wardrobe.worn("plain", None))

    def test_an_act_of_a_figure_is_named_with_its_element(self) -> None:
        project = self.project(TEXT, doll({"after": 50, "action": "wave"}))
        timed = layout(project, guessed(project)).scenes[1]
        ensemble = gathered(project, self.stores)
        with self.assertRaisesRegex(Exception, r"^elements\[1\]\.acts\[0\]\.after: starts"):
            rehearsed(project, project.scenes[1], timed, ensemble)


class SceneryTest(RehearseTest):
    def test_every_scene_is_directed_in_its_own_time_and_environment(self) -> None:
        settings = [{"after": 1, "holds": ["cold"]}]
        document = self.project(doll(place="gate"), situations=settings).model_dump()
        document["format"].update(width=1080, height=1920)
        document["seed"] = 5
        project = Project.model_validate(document)
        ensemble = gathered(project, self.stores)
        laid = layout(project, guessed(project))
        found = sceneries(project, laid, ensemble)
        self.assertEqual(list(found), ["before", "walk"])
        self.assertEqual((found["before"].around, found["before"].roles), (None, {}))
        made = found["walk"]
        self.assertEqual(made.around, ensemble.worlds["meadow@v1"].definition)
        self.assertEqual((made.space, made.scene), (Space(1080 / 1920), project.scenes[1]))
        self.assertEqual(made.life, life(5, project.scenes[1], laid.scenes[1], 10))
        self.assertEqual(
            made.roles, rehearsed(project, project.scenes[1], laid.scenes[1], ensemble)
        )


class EdgeTest(RehearseTest):
    def test_a_scene_whose_camera_leaves_the_environment_is_named(self) -> None:
        fine = {"show": ["gate"], "follow": True}
        away = {"after": 1, "show": ["mill"], "seconds": 0}
        project = self.project(doll(place="gate"), camera=[fine, away])
        document = project.model_dump()
        ref = "meadow@v1"
        self.assertEqual([str(one) for one in problems(project, self.stores)], [])
        document["scenes"][1]["elements"][0].update(place=None, across=7)
        document["scenes"][1]["camera"] = [{"after": 1, "seconds": 0, "frame": "wide"}]
        wide = Project.model_validate(document)
        laid = layout(wide, guessed(wide))
        ensemble = gathered(wide, self.stores)
        world = ensemble.worlds[ref]
        for burn_in in (False, True):
            with self.subTest(burn_in=burn_in):
                shown = wide.model_copy(
                    update={"captions": wide.captions.model_copy(update={"burn_in": burn_in})}
                )
                roles = rehearsed(shown, shown.scenes[1], laid.scenes[1], ensemble)
                made = Scenery(
                    Space(16 / 9),
                    shown.scenes[1],
                    roles,
                    life(shown.seed, shown.scenes[1], laid.scenes[1], 10),
                    world.definition,
                )
                played = {0: play(made, 0)}
                filmed = Filmed(made, played, laid.scenes[1], 10, burn_in, world)
                expected = check(filmed, path(filmed))
                self.assertIsNotNone(expected)
                self.assertIn("scene walk: ", str(expected))
                self.assertIn(f"beyond the right edge of {ref}", str(expected))
                self.assertEqual(
                    [str(one) for one in problems(shown, self.stores)],
                    [f"scenes[1].camera: {expected}"],
                )

    def test_a_shot_after_a_guessed_end_is_no_problem(self) -> None:
        self.assertEqual(self.found(doll({"after": 50, "go": "well"}), camera=[{"after": 50}]), [])

    def test_the_picture_is_as_wide_as_the_video(self) -> None:
        document = self.project(doll(across=6.5), camera=[{}]).model_dump()
        self.assertTrue(problems(Project.model_validate(document), self.stores))
        document["format"].update(width=1080, height=1920)
        self.assertEqual(problems(Project.model_validate(document), self.stores), [])
