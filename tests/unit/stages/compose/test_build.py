import hashlib
import json
import re
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Any

from animonio.character.figure.files import open_figure
from animonio.character.freeze import freeze
from animonio.character.layers import REQUIRED
from animonio.character.load import load as load_character
from animonio.environment.frozen import load_version
from animonio.generation.puppet.model import parse
from animonio.spec.models import CharacterElement
from animonio.spec.problems import SpecError
from animonio.stages.compose.acting.camera import Filmed
from animonio.stages.compose.acting.direct import Role, Scenery, begun
from animonio.stages.compose.acting.footsteps import STEPS
from animonio.stages.compose.acting.lively.calls import CALLS, FOLDER
from animonio.stages.compose.acting.lively.life import life
from animonio.stages.compose.acting.lively.told import ACTING
from animonio.stages.compose.acting.rehearse import gathered, rehearsed
from animonio.stages.compose.acting.space import Space
from animonio.stages.compose.acting.stage import filmed_stage, play, stage
from animonio.stages.compose.acting.surround import surroundings
from animonio.stages.compose.build import (
    COMPOSITION,
    STATIC,
    Composed,
    clip_lengths,
    compose,
    font_size,
    frame,
    percent,
    seconds,
    world_cuts,
)
from animonio.stages.compose.figure import THREE, import_map
from animonio.stages.compose.inputs import ComposeError
from animonio.stages.compose.puppet import blinking, model
from animonio.stages.compose.schedule import schedule
from animonio.stages.compose.tracks import Spoken, Video
from animonio.stages.timeline.layout import TimelineError, read
from tests.unit.character.samples.drawings import definition, write_character
from tests.unit.environment.worlds import frozen_world
from tests.unit.generation.puppet.puppets import inp, payload, puppet, textures, write_puppet
from tests.unit.stages.compose.studio import LOGO, PAPER, Studio, document, write_dummy
from tests.unit.stages.fakes import FakeClips, picture

GOLDEN = "f44f1f575edd7e4e305581e92345c7290aa5b1c5285f5ef577598dbf7c6f7122"
DATA = re.compile(r'<script id="animonio-data" type="application/json">(.*?)</script>')
REFERENCE = re.compile(r'(?:src|href)="([^"]+)"')
STYLE = re.compile(r'style="([^"]*)"')
HIDDEN = [0.0, 0.0, 0.0, 1.0]
REST = [1.0, 0.0, 0.0, 1.0]
FILES = [
    "assets/logo.png",
    "assets/paper.svg",
    "characters/ada/v1/layers/body.svg",
    "characters/ada/v1/layers/eyes-open.svg",
    "characters/ada/v1/layers/head.svg",
    "characters/ada/v1/layers/mouth/a.svg",
    "characters/max/v1/layers/body.svg",
    "characters/max/v1/layers/eyes-closed.svg",
    "characters/max/v1/layers/eyes-open.svg",
    "characters/max/v1/layers/head.svg",
    "characters/max/v1/layers/mouth/b.svg",
    "characters/max/v1/layers/mouth/g.svg",
    "characters/max/v1/layers/mouth/x.svg",
    "characters/max/v1/layers/poses/wave.svg",
    "composition.css",
    "fonts/noto-sans-regular.ttf",
    "fonts/ofl.txt",
    "index.html",
    "player.js",
]


def faded(start: int, end: int) -> list[Any]:
    return [
        [0, HIDDEN],
        [start, [0.488, 0.0, 0.0, 1.0]],
        [start + 1, [0.784, 0.0, 0.0, 1.0]],
        [start + 2, [0.936, 0.0, 0.0, 1.0]],
        [start + 3, [0.992, 0.0, 0.0, 1.0]],
        [start + 4, REST],
        [end - 4, [0.992, 0.0, 0.0, 1.0]],
        [end - 3, [0.936, 0.0, 0.0, 1.0]],
        [end - 2, [0.784, 0.0, 0.0, 1.0]],
        [end - 1, [0.488, 0.0, 0.0, 1.0]],
        [end, HIDDEN],
    ]


class HelperTest(unittest.TestCase):
    def test_durations_are_seconds_with_at_most_six_decimals(self) -> None:
        self.assertEqual(
            [seconds(80, 10), seconds(15, 10), seconds(301, 30), seconds(1, 3)],
            ["8.0", "1.5", "10.033333", "0.333333"],
        )

    def test_fractions_become_percentages(self) -> None:
        self.assertEqual([percent(0.3), percent(0.875), percent(1)], ["30%", "87.5%", "100%"])

    def test_font_sizes_are_shares_of_the_video_height(self) -> None:
        video = Video(30, 1920, 1080)
        self.assertEqual(
            [font_size(video, 0.08), font_size(video, 0.05)],
            ["font-size: 86px", "font-size: 54px"],
        )

    def test_milliseconds_round_to_the_nearest_frame(self) -> None:
        self.assertEqual(
            [frame(400, 10), frame(449, 10), frame(450, 10), frame(1001, 30)], [4, 4, 4, 30]
        )


class ComposeTest(unittest.TestCase):
    studio: Studio
    clips: FakeClips

    def setUp(self) -> None:
        self.studio = Studio()
        self.addCleanup(self.studio.workspace.cleanup)
        self.clips = FakeClips({})

    def compose(self, value: dict[str, Any] | None = None) -> Composed:
        studio = self.studio
        project = studio.project(document() if value is None else value)
        return compose(project, studio.source, studio.stores, studio.work, self.clips.tools())

    def page(self) -> str:
        return (self.studio.work / COMPOSITION / "index.html").read_text(encoding="utf-8")

    def nodes(self) -> dict[str, Any]:
        match = DATA.search(self.page())
        if match is None:
            self.fail("the page holds no animonio data")
        return {node["id"]: node for node in json.loads(match.group(1))["nodes"]}

    def failure(self, value: dict[str, Any]) -> str:
        with self.assertRaises(ComposeError) as raised:
            self.compose(value)
        return str(raised.exception)


class DirectoryTest(ComposeTest):
    def test_writes_every_file_the_composition_needs_and_nothing_else(self) -> None:
        composed = self.compose()
        directory = self.studio.work / COMPOSITION
        self.assertEqual(composed, Composed(directory, 80, 10))
        self.assertEqual(
            sorted(
                path.relative_to(directory).as_posix()
                for path in directory.rglob("*")
                if path.is_file()
            ),
            FILES,
        )

    def test_static_sources_and_assets_are_copied_unchanged(self) -> None:
        self.compose()
        directory = self.studio.work / COMPOSITION
        for name in (
            "composition.css",
            "player.js",
            "fonts/noto-sans-regular.ttf",
            "fonts/ofl.txt",
        ):
            with self.subTest(name=name):
                self.assertEqual((directory / name).read_bytes(), (STATIC / name).read_bytes())
        self.assertEqual((directory / "assets/paper.svg").read_bytes(), PAPER)
        self.assertEqual((directory / "assets/logo.png").read_bytes(), LOGO)

    def test_every_file_the_page_names_lies_inside_the_directory(self) -> None:
        self.compose()
        directory = self.studio.work / COMPOSITION
        named = REFERENCE.findall(self.page())
        self.assertEqual(len(named), 16)
        for reference in named:
            with self.subTest(reference=reference):
                target = (directory / reference).resolve()
                self.assertTrue(target.is_relative_to(directory.resolve()))
                self.assertTrue(target.is_file())

    def test_the_same_project_gives_the_same_bytes(self) -> None:
        self.compose()
        first = self.page()
        self.compose()
        self.assertEqual(self.page(), first)
        self.assertEqual(hashlib.sha256(first.encode()).hexdigest(), GOLDEN)

    def test_a_second_run_removes_files_it_no_longer_needs(self) -> None:
        self.compose()
        value = document()
        del value["scenes"][0]["elements"][2]
        self.compose(value)
        self.assertFalse((self.studio.work / COMPOSITION / "assets/logo.png").exists())


class PageTest(ComposeTest):
    def test_the_root_carries_the_timing_hyperframes_reads(self) -> None:
        self.compose()
        self.assertIn(
            '<div id="root" data-composition-id="main" data-start="0" data-duration="8.0" '
            'data-fps="10" data-width="64" data-height="48" data-no-timeline '
            'style="width: 64px; height: 48px">',
            self.page(),
        )
        self.assertIn('<meta name="viewport" content="width=64, height=48">', self.page())

    def test_scenes_hold_their_background_and_elements_in_drawing_order(self) -> None:
        self.compose()
        self.assertIn(
            '<section id="scene-intro" class="scene"><img class="background" '
            'src="assets/paper.svg" alt=""><div id="element-intro-0" class="element character" '
            'style="left: 30%; top: 60%">',
            self.page(),
        )
        self.assertIn(
            '<div id="element-intro-1" class="element text" style="left: 50%; top: 20%; '
            'font-size: 4px">Meet Max</div><img id="element-intro-2" class="element image" '
            'src="assets/logo.png" alt="" style="left: 85%; top: 15%"></section>\n'
            '<section id="scene-outro" class="scene"><div id="element-outro-0"',
            self.page(),
        )

    def test_inline_styles_only_place_and_size_elements(self) -> None:
        self.compose()
        properties = {
            declaration.split(":")[0].strip()
            for style in STYLE.findall(self.page())
            for declaration in style.split(";")
        }
        self.assertEqual(properties, {"font-size", "height", "left", "top", "width"})

    def test_text_is_escaped(self) -> None:
        value = document()
        value["scenes"][0]["elements"][1]["text"] = "<b>Tom & Jerry</b>"
        self.compose(value)
        self.assertIn(">&lt;b&gt;Tom &amp; Jerry&lt;/b&gt;</div>", self.page())

    def test_scenes_cut_in_and_out_on_the_timeline(self) -> None:
        self.compose()
        nodes = self.nodes()
        self.assertEqual(
            nodes["scene-intro"], {"id": "scene-intro", "motion": [[0, REST], [60, HIDDEN]]}
        )
        self.assertEqual(nodes["scene-outro"]["motion"], [[0, HIDDEN], [60, REST], [80, HIDDEN]])


class CharacterTest(ComposeTest):
    def test_layers_stack_body_head_eyes_and_mouth_with_one_shown_per_slot(self) -> None:
        self.compose()
        folder = "characters/ada/v1/layers"
        switched = '<img class="layer" data-slot="{}" data-part="{}" src="{}/{}.svg" alt="">'
        self.assertIn(
            '<div id="element-outro-0" class="element character" style="left: 50%; top: 50%">'
            '<div class="rig" style="width: 64px; height: 96px">'
            + switched.format("pose", "body", folder, "body")
            + f'<img class="layer" src="{folder}/head.svg" alt="">'
            + switched.format("eyes", "eyes-open", folder, "eyes-open")
            + switched.format("mouth", "mouth/a", folder, "mouth/a")
            + "</div></div></section>",
            self.page(),
        )

    def test_layers_come_from_the_frozen_version(self) -> None:
        working = self.studio.characters / "max" / "layers" / "body.svg"
        frozen = self.studio.characters / "max" / "v1" / "layers" / "body.svg"
        working.write_bytes(b"<svg/>")
        self.compose()
        published = self.studio.work / COMPOSITION / "characters/max/v1/layers/body.svg"
        self.assertEqual(published.read_bytes(), frozen.read_bytes())

    def test_the_mouth_follows_the_cue_file_of_every_line_the_character_speaks(self) -> None:
        self.compose()
        self.assertEqual(
            self.nodes()["element-intro-0"]["slots"]["mouth"],
            [[0, "mouth/x"], [9, "mouth/b"], [16, "mouth/g"], [24, "mouth/x"]],
        )

    def test_a_portrait_rests_its_mouth_and_needs_no_cues(self) -> None:
        (self.studio.work / "cues" / "intro-1.json").unlink()
        value = document()
        value["characters"]["max"]["ref"] = "ada@v1"
        value["scenes"][0]["elements"][0]["pose"] = None
        self.compose(value)
        self.assertEqual(self.nodes()["element-intro-0"]["slots"]["mouth"], [[0, "mouth/a"]])

    def test_the_pose_switches_at_the_lines_the_scene_names(self) -> None:
        self.compose()
        self.assertEqual(
            self.nodes()["element-intro-0"]["slots"]["pose"], [[0, "poses/wave"], [28, "body"]]
        )

    def test_blinks_and_breathing_follow_the_seed_of_the_project(self) -> None:
        self.compose()
        character = self.nodes()["element-intro-0"]
        self.assertEqual(
            character["slots"]["eyes"], [[0, "eyes-open"], [36, "eyes-closed"], [38, "eyes-open"]]
        )
        self.assertEqual(character["breath"][:3], [[0, 1.0013], [1, 0.9997], [2, 0.9982]])
        self.assertEqual(len(character["breath"]), 60)
        value = document()
        value["seed"] = 4
        self.compose(value)
        self.assertEqual(
            self.nodes()["element-intro-0"]["slots"]["eyes"],
            [[0, "eyes-open"], [33, "eyes-closed"], [35, "eyes-open"]],
        )

    def test_the_character_enters_and_exits_with_its_animations(self) -> None:
        self.compose()
        self.assertEqual(
            self.nodes()["element-intro-0"]["motion"],
            [
                [0, [1.0, -32.77, 0.0, 1.0]],
                [1, [1.0, -13.82, 0.0, 1.0]],
                [2, [1.0, -4.1, 0.0, 1.0]],
                [3, [1.0, -0.51, 0.0, 1.0]],
                [4, REST],
                *faded(40, 60)[6:],
            ],
        )

    def test_only_characters_on_screen_are_loaded(self) -> None:
        value = document()
        value["characters"]["zed"] = {"ref": "zed@v1", "voice": "narrator"}
        value["scenes"][0]["lines"][1] = {"id": "intro-2", "speaker": "zed", "text": "Hello."}
        self.compose(value)
        self.assertIn("element-intro-0", self.nodes())

    def test_everything_a_character_cannot_do_is_reported_before_anything_is_drawn(self) -> None:
        value = document()
        value["scenes"][0]["elements"][0].update(pose="jump", poses={"intro-2": "fly"})
        with self.assertRaises(SpecError) as raised:
            self.compose(value)
        self.assertEqual(
            str(raised.exception),
            "scenes[0].elements[0].pose: max@v1 has no pose 'jump'\n"
            "scenes[0].elements[0].poses.intro-2: max@v1 has no pose 'fly'",
        )
        self.assertFalse((self.studio.work / COMPOSITION).exists())

    def test_cue_shapes_the_character_lacks_ask_for_animonio_lipsync_again(self) -> None:
        write_character(self.studio.characters, "kim", definition(name="Kim"), REQUIRED)
        freeze(load_character(self.studio.characters, "kim"))
        value = document()
        value["characters"]["max"]["ref"] = "kim@v1"
        value["scenes"][0]["elements"][0]["pose"] = None
        self.assertEqual(
            self.failure(value),
            "line intro-1: kim@v1 has no mouth G, X; run animonio lipsync again",
        )

    def test_a_missing_cue_file_asks_for_animonio_lipsync(self) -> None:
        cues = self.studio.work / "cues" / "intro-1.json"
        cues.unlink()
        self.assertEqual(
            self.failure(document()),
            f"line intro-1: no mouth cues at {cues}; run animonio lipsync first",
        )


class PuppetTest(ComposeTest):
    def setUp(self) -> None:
        super().setUp()
        write_puppet(self.studio.characters, "mia")
        freeze(load_character(self.studio.characters, "mia"))

    def rigged(self, **fields: object) -> dict[str, Any]:
        value = document()
        value["characters"]["max"]["ref"] = "mia@v1"
        element = value["scenes"][0]["elements"][0]
        del element["pose"], element["poses"]
        element.update(fields)
        return value

    def test_a_puppet_is_drawn_on_a_canvas_from_its_converted_model(self) -> None:
        self.compose(self.rigged())
        directory = self.studio.work / COMPOSITION
        folder = directory / "characters/mia/v1/puppet"
        data, images = model(parse(puppet()), "mia@v1")
        self.assertEqual(
            (folder / "model.json").read_bytes(), json.dumps(data, separators=(",", ":")).encode()
        )
        self.assertEqual(
            [(folder / f"textures/{number}.png").read_bytes() for number in range(4)], images
        )
        self.assertFalse((folder / "textures/4.png").exists())
        for name in ("pixi/pixi.min.js", "pixi/mit.txt"):
            with self.subTest(name=name):
                self.assertEqual((directory / name).read_bytes(), (STATIC / name).read_bytes())
        self.assertIn(
            '<div id="element-intro-0" class="element character" style="left: 30%; top: 60%">'
            '<canvas class="puppet" width="64" height="96"></canvas></div>',
            self.page(),
        )
        self.assertIn(
            '<script src="pixi/pixi.min.js"></script><script src="player.js"></script>',
            self.page(),
        )

    def test_the_puppet_track_drives_the_parameters_its_model_has(self) -> None:
        self.compose(self.rigged(turn={"head_roll": 6}, turns={"intro-2": {}}))
        node = self.nodes()["element-intro-0"]
        self.assertEqual(
            node["motion"],
            [
                [0, [1.0, -32.77, 0.0, 1.0]],
                [1, [1.0, -13.82, 0.0, 1.0]],
                [2, [1.0, -4.1, 0.0, 1.0]],
                [3, [1.0, -0.51, 0.0, 1.0]],
                [4, REST],
                *faded(40, 60)[6:],
            ],
        )
        timing = schedule(3, "element-intro-0", 0, 60, 10)
        self.assertEqual(
            node["puppet"],
            {
                "model": "characters/mia/v1/puppet/model.json",
                "params": {
                    "ParamMouthOpenY": [[0, 0.0], [9, 0.2], [16, 0.1], [24, 0.0]],
                    "ParamEyeLOpen": [list(key) for key in blinking(timing)["ParamEyeLOpen"]],
                    "ParamAngleZ": [[0, 6.0], [28, 5.0625], [29, 3.0], [30, 0.9375], [31, 0.0]],
                },
            },
        )
        self.assertNotIn("slots", node)

    def test_a_frozen_puppet_animonio_cannot_draw_is_reported(self) -> None:
        character = load_character(self.studio.characters, "mia")
        broken = puppet().replace(b'"Normal"', b'"Screen"', 1)
        character.puppet["model.inp"].write_bytes(broken)
        version = freeze(character)
        model_file = version / "puppet" / "model.inp"
        value = self.rigged()
        value["characters"]["max"]["ref"] = "mia@v2"
        self.assertEqual(
            self.failure(value),
            f"scenes[0].elements[0].character: {model_file} part '12_torso' blends with Screen, "
            "but animonio draws only Normal",
        )

    def test_a_frozen_puppet_with_a_broken_texture_names_its_version(self) -> None:
        character = load_character(self.studio.characters, "mia")
        broken = inp(payload(), [b"not a png", *textures()[1:]])
        character.puppet["model.inp"].write_bytes(broken)
        freeze(character)
        value = self.rigged()
        value["characters"]["max"]["ref"] = "mia@v2"
        self.assertEqual(
            self.failure(value),
            "mia@v2 has a texture that is no PNG image; run animonio character rig again",
        )


class StagedTest(ComposeTest):
    def setUp(self) -> None:
        super().setUp()
        self.dummy = write_dummy(self.studio.characters)
        freeze(self.dummy)

    def modelled(self, outfit: str | None = None, **fields: object) -> dict[str, Any]:
        value = document()
        value["characters"]["max"].update(ref="dummy@v1", outfit=outfit)
        element = value["scenes"][0]["elements"][0]
        del element["pose"], element["poses"], element["y"]
        element.update(fields)
        return value

    def stage(self, scene: str = "intro") -> Any:
        path = self.studio.work / COMPOSITION / "stages" / f"{scene}.json"
        return json.loads(path.read_text(encoding="utf-8"))


class FigureTest(StagedTest):
    def test_the_3d_characters_of_a_scene_share_one_picture_that_fills_the_video(self) -> None:
        value = self.modelled()
        elements = value["scenes"][0]["elements"]
        elements.append({"type": "character", "character": "max", "id": "twin", "x": 0.8})
        self.compose(value)
        page = self.page()
        self.assertEqual(page.count("<canvas"), 1)
        self.assertIn('<canvas id="stage-intro" class="element figure"></canvas>', page)
        self.assertLess(page.index('id="stage-intro"'), page.index('id="element-intro-1"'))
        nodes = self.nodes()
        self.assertFalse({"element-intro-0", "element-intro-3"} & set(nodes))
        self.assertEqual(
            nodes["stage-intro"],
            {
                "id": "stage-intro",
                "motion": [[0, REST], [60, HIDDEN]],
                "stage": "stages/intro.json",
            },
        )
        self.assertEqual((self.stage()["size"], len(self.stage()["cast"])), ([64, 48], 2))

    def test_the_steps_of_a_3d_character_are_written_next_to_the_composition(self) -> None:
        self.compose(self.modelled(acts=[{"go": {"x": 0.6}}]))
        steps = json.loads((self.studio.work / STEPS).read_text(encoding="utf-8"))
        self.assertEqual((list(steps), steps["outro"]), (["intro", "outro"], []))
        self.assertGreater(len(steps["intro"]), 1)

    def test_what_a_3d_character_does_on_its_own_is_written_and_drawn(self) -> None:
        value = self.modelled(acts=[{"look": "viewer"}])
        value["scenes"][0]["sounds"] = [{"asset": "logo", "after": 1, "gain": 1}]
        value["scenes"][0]["situations"] = [{"holds": ["dark"]}]
        self.compose(value)
        told = json.loads((self.studio.work / ACTING).read_text(encoding="utf-8"))
        self.assertEqual((list(told), told["outro"]), (["intro", "outro"], []))
        self.assertIn("plays startle", [deed["does"] for deed in told["intro"]])
        lively = self.stage()["cast"][0]
        self.assertIn("eyes/wide", lively["shapes"])
        value["scenes"][0]["elements"][0]["lively"] = 0
        self.compose(value)
        self.assertNotEqual(self.stage()["cast"][0]["turns"], lively["turns"])

    def test_every_scene_with_a_3d_character_has_a_stage_of_its_own(self) -> None:
        value = self.modelled()
        value["scenes"][1]["elements"][0]["character"] = "max"
        self.compose(value)
        self.assertEqual(self.nodes()["stage-outro"]["motion"][:2], [[0, HIDDEN], [60, REST]])
        frames = [frame for frame, _ in self.stage("outro")["cast"][0]["motion"]]
        self.assertEqual(frames, [0, 60, 80])

    def test_flat_characters_keep_their_own_picture_beside_a_3d_one(self) -> None:
        value = self.modelled()
        value["scenes"][0]["elements"].insert(0, {"type": "character", "character": "ada"})
        self.compose(value)
        page = self.page()
        self.assertLess(page.index('id="element-intro-0"'), page.index('id="stage-intro"'))
        self.assertNotIn('id="element-intro-1"', page)
        self.assertEqual(len(self.stage()["cast"]), 1)

    def test_its_model_and_three_js_travel_with_the_composition(self) -> None:
        self.compose(self.modelled())
        directory = self.studio.work / COMPOSITION
        self.assertEqual(
            (directory / "characters/dummy/v1/model/character.glb").read_bytes(),
            self.dummy.model.read_bytes(),
        )
        for name in THREE:
            with self.subTest(name=name):
                self.assertEqual((directory / name).read_bytes(), (STATIC / name).read_bytes())
        self.assertIn(f'{import_map()}<script src="player.js"></script>', self.page())
        self.assertFalse((directory / "pixi").exists())
        self.compose()
        self.assertFalse((directory / "three").exists())
        self.assertFalse((directory / "figure.js").exists())
        self.assertFalse((directory / "stages").exists())
        self.assertNotIn("importmap", self.page())

    def test_the_stage_is_what_the_acting_makes_of_the_scene(self) -> None:
        acts = [{"line": "intro-2", "action": "wave", "look": "sign"}]
        value = self.modelled(acts=acts, until_line="intro-2")
        value["scenes"][0]["elements"][2]["id"] = "sign"
        self.compose(value)
        project = self.studio.project(value)
        element = project.scenes[0].elements[0]
        if not isinstance(element, CharacterElement):
            self.fail("the first element is no character")
        timed = read(project, self.studio.work).scenes[0]
        shown = (0, 52)
        dummy = open_figure(self.studio.characters / "dummy" / "v1", "dummy")
        role = Role(
            element,
            dummy,
            dummy.wardrobe.worn("plain", None),
            shown,
            10,
            begun("scenes[0].elements[0]", element, timed, shown, 10),
            [Spoken(4, 24, ((0.0, "X"), (0.5, "B"), (1.2, "G")))],
            schedule(3, "element-intro-0", *shown, 10),
            self.studio.stores.library,
        )
        lived = life(3, project.scenes[0], timed, 10)
        made = Scenery(Space(64 / 48), project.scenes[0], {0: role}, lived)
        expected = stage(made, 64, 48)
        self.assertEqual(self.stage(), json.loads(json.dumps(expected)))
        text = (self.studio.work / COMPOSITION / "stages" / "intro.json").read_text("utf-8")
        self.assertNotIn(" ", text)

    def test_an_act_after_the_character_has_left_is_reported_with_its_path(self) -> None:
        value = self.modelled(acts=[{"after": 3, "action": "wave"}], until_line="intro-1")
        self.assertEqual(
            self.failure(value),
            "scenes[0].elements[0].acts[0].after: starts 0.60 s after the character has left",
        )

    def test_it_wears_the_outfit_the_project_names_with_its_accessories(self) -> None:
        for outfit, groups in (
            (None, ["arms", "body", "hands", "legs", "shirt", "shorts", "watch"]),
            ("winter", ["body", "coat", "hands", "hat", "legs", "shorts"]),
        ):
            with self.subTest(outfit=outfit):
                self.compose(self.modelled(outfit))
                self.assertEqual(self.stage()["cast"][0]["groups"], groups)

    def test_each_scene_dresses_it_anew_and_puts_things_in_its_hands(self) -> None:
        value = self.modelled("winter", holds={"left": "flag"})
        value["scenes"][1]["elements"][0] |= {"character": "max", "outfit": "plain"}
        self.compose(value)
        published = "characters/dummy/v1/model/props/flag.glb"
        (first,), (second,) = self.stage()["cast"], self.stage("outro")["cast"]
        self.assertEqual((first["holds"], second["holds"]), ({"left": published}, {}))
        self.assertIn("coat", first["groups"])
        self.assertIn("shirt", second["groups"])
        self.assertEqual(
            (self.studio.work / COMPOSITION / published).read_bytes(),
            self.dummy.props["flag"].read_bytes(),
        )

    def test_a_thing_that_nobody_holds_stays_out_of_the_composition(self) -> None:
        self.compose(self.modelled())
        self.assertFalse(list((self.studio.work / COMPOSITION).rglob("flag.glb")))

    def test_a_puppet_and_a_3d_character_share_a_composition(self) -> None:
        write_puppet(self.studio.characters, "mia")
        freeze(load_character(self.studio.characters, "mia"))
        value = self.modelled()
        value["characters"]["ada"]["ref"] = "mia@v1"
        self.compose(value)
        self.assertIn(
            f'<script src="pixi/pixi.min.js"></script>{import_map()}<script src="player.js">',
            self.page(),
        )


class WorldTest(StagedTest):
    def setUp(self) -> None:
        super().setUp()
        frozen_world(self.studio.stores.environments, "meadow")
        self.clips = FakeClips({"brook.mp4": "h264", "mill-%d.png": "png"}, frames=25)

    def around(self, **scene: object) -> dict[str, Any]:
        value = self.modelled(x=0.5)
        del value["scenes"][0]["background"]
        value["scenes"][0] |= {"environment": "meadow@v1"} | scene
        return value

    def test_the_environment_is_drawn_behind_everything_else(self) -> None:
        value = self.around()
        value["scenes"][0]["elements"].insert(0, {"type": "character", "character": "ada"})
        self.compose(value)
        self.assertIn(
            '<section id="scene-intro" class="scene">'
            '<canvas id="stage-intro" class="element figure"></canvas>'
            '<div id="element-intro-0"',
            self.page(),
        )
        self.assertEqual(self.page().count("<canvas"), 1)
        self.assertNotIn('id="element-intro-1"', self.page())
        self.assertEqual(self.nodes()["stage-intro"]["stage"], "stages/intro.json")

    def test_a_scene_without_a_3d_character_shows_its_environment(self) -> None:
        value = self.around()
        value["scenes"][1] |= {"environment": "meadow@v1", "camera": [{"show": ["oak"]}]}
        self.compose(value)
        self.assertEqual(self.page().count("<canvas"), 2)
        stage = self.stage("outro")
        self.assertEqual((stage["cast"], stage["world"]["ref"]), ([], "meadow@v1"))
        self.assertEqual(stage["camera"][0][0], 60)
        self.assertLess(
            self.page().index('id="stage-outro"'), self.page().index('id="element-outro-0"')
        )

    def test_the_stage_is_what_the_camera_sees_of_the_scene(self) -> None:
        value = self.around(camera=[{}, {"line": "intro-2", "frame": "close"}])
        for burn_in in (True, False):
            with self.subTest(burn_in=burn_in):
                value["captions"]["burn_in"] = burn_in
                self.compose(value)
                project = self.studio.project(value)
                timed = read(project, self.studio.work).scenes[0]
                world = load_version(self.studio.stores.environments, "meadow@v1")
                ensemble = gathered(project, self.studio.stores)
                role = replace(
                    rehearsed(project, project.scenes[0], timed, ensemble)[0],
                    lines=[Spoken(4, 24, ((0.0, "X"), (0.5, "B"), (1.2, "G")))],
                )
                scene = project.scenes[0]
                lived = life(project.seed, scene, timed, 10)
                made = Scenery(Space(64 / 48), scene, {0: role}, lived, world.definition)
                filmed = Filmed(made, {0: play(made, 0)}, timed, 10, burn_in, world)
                clips = {
                    "brook": [Path(f"{n}.webp") for n in range(25)],
                    "mill": [Path(f"{n}.webp") for n in range(25)],
                }
                around = surroundings(world, clips, timed)
                expected = filmed_stage(filmed, Video(10, 64, 48), around)
                self.assertEqual(self.stage(), json.loads(json.dumps(expected)))

    def test_every_file_of_the_environment_travels_with_the_composition(self) -> None:
        self.compose(self.around())
        directory = self.studio.work / COMPOSITION
        folder = directory / "environments" / "meadow" / "v1"
        frozen = self.studio.stores.environments / "meadow" / "v1"
        for name in ("models/tree.glb", "pictures/grass.png", "pictures/sky.svg"):
            with self.subTest(name=name):
                self.assertEqual((folder / name).read_bytes(), (frozen / name).read_bytes())
        self.assertEqual((folder / "clips/brook/25.webp").read_bytes(), b"brook.mp4 25")
        self.assertEqual((folder / "clips/mill/3.webp").read_bytes(), b"mill-%d.png 3")
        self.assertFalse((folder / "environment.yml").exists())
        self.assertTrue((directory / "characters/dummy/v1/model/character.glb").is_file())
        self.assertTrue((directory / "world.js").is_file())

    def test_a_clip_of_an_environment_is_cut_once_for_its_longest_scene(self) -> None:
        value = self.around()
        value["scenes"][1] |= {"environment": "meadow@v1", "camera": [{"show": ["oak"]}]}
        value["scenes"][1]["elements"] = []
        value["scenes"].reverse()
        self.studio.write_json(
            "timeline.json",
            {
                "fps": 10,
                "frames": 80,
                "scenes": [
                    {"id": "outro", "start": 0, "end": 20, "lines": []},
                    {
                        "id": "intro",
                        "start": 20,
                        "end": 80,
                        "lines": [
                            {"id": "intro-1", "start": 24, "end": 44},
                            {"id": "intro-2", "start": 48, "end": 72},
                        ],
                    },
                ],
            },
        )
        self.compose(value)
        frozen = self.studio.stores.environments / "meadow" / "v1" / "clips"
        self.assertEqual(
            [
                (call[call.index("-i") + 1], call[call.index("-frames:v") + 1])
                for call in self.clips.cut
            ],
            [(str(frozen / "brook.mp4"), "60"), (str(frozen / "mill/mill-%d.png"), "60")],
        )
        self.assertNotIn("-framerate", self.clips.cut[0])
        self.assertEqual(self.clips.cut[1][:2], ["-framerate", "12.0"])
        self.assertIn("setpts=PTS-STARTPTS,fps=10:round=up,format=bgra", self.clips.cut[1])

    def test_the_longest_scene_counts_wherever_it_is(self) -> None:
        value = self.around()
        value["scenes"][1] |= {"environment": "meadow@v1", "camera": [{"show": ["oak"]}]}
        world = load_version(self.studio.stores.environments, "meadow@v1")
        for first, longest in (("meadow@v1", 60), (None, 20)):
            with self.subTest(first=first):
                value["scenes"][0]["environment"] = first
                project = self.studio.project(value)
                laid = read(project, self.studio.work)
                self.assertEqual(
                    world_cuts(project, laid, {"meadow@v1": world}),
                    {
                        "meadow@v1.brook": (world.clips["brook"], longest),
                        "meadow@v1.mill": (world.clips["mill"], longest),
                    },
                )

    def test_names_that_the_environment_lacks_are_reported(self) -> None:
        with self.assertRaises(SpecError) as raised:
            self.compose(self.around(camera=[{"show": ["moon"]}]))
        self.assertEqual(
            str(raised.exception),
            "scenes[0].camera[0].show[0]: unknown name 'moon', expected one of: "
            "brook, gate, max, mill, oak, sign, well",
        )

    def test_a_camera_that_shows_too_much_is_reported(self) -> None:
        value = self.around(camera=[{}])
        del value["scenes"][0]["elements"][0]["x"]
        value["scenes"][0]["elements"][0]["across"] = 7.5
        self.assertIn("beyond the right edge of meadow@v1", self.failure(value))


class ElementTest(ComposeTest):
    def test_text_and_images_enter_and_exit_with_their_animations(self) -> None:
        self.compose()
        nodes = self.nodes()
        self.assertEqual(
            nodes["element-intro-1"]["motion"],
            [
                [0, [0.488, 0.0, 1.47, 1.0]],
                [1, [0.784, 0.0, 0.62, 1.0]],
                [2, [0.936, 0.0, 0.18, 1.0]],
                [3, [0.992, 0.0, 0.02, 1.0]],
                [4, REST],
                [20, [0.992, 0.0, 0.02, 1.0]],
                [21, [0.936, 0.0, 0.18, 1.0]],
                [22, [0.784, 0.0, 0.62, 1.0]],
                [23, [0.488, 0.0, 1.47, 1.0]],
                [24, HIDDEN],
            ],
        )
        self.assertEqual(
            nodes["element-intro-2"],
            {
                "id": "element-intro-2",
                "motion": [
                    [0, HIDDEN],
                    [28, [0.488, 0.0, 0.0, 0.7952]],
                    [29, [0.784, 0.0, 0.0, 0.9136]],
                    [30, [0.936, 0.0, 0.0, 0.9744]],
                    [31, [0.992, 0.0, 0.0, 0.9968]],
                    [32, REST],
                    [56, [1.0, 0.51, 0.0, 1.0]],
                    [57, [1.0, 4.1, 0.0, 1.0]],
                    [58, [1.0, 13.82, 0.0, 1.0]],
                    [59, [1.0, 32.77, 0.0, 1.0]],
                    [60, HIDDEN],
                ],
            },
        )

    def test_text_the_bundled_font_lacks_is_refused(self) -> None:
        value = document()
        value["scenes"][0]["elements"][1]["text"] = "Meet 日本"
        self.assertEqual(
            self.failure(value),
            "scenes[0].elements[1].text: 'Meet 日本' has characters the bundled font Noto Sans "
            "lacks: '日', '本'",
        )


class ClipTest(ComposeTest):
    def setUp(self) -> None:
        super().setUp()
        for name in ("forest.mp4", "sparks.webm"):
            (self.studio.source / name).write_bytes(b"video")
        self.clips = FakeClips({"forest.mp4": "h264", "sparks.webm": "vp9"}, frames=25)

    def clipped(self, **scene: object) -> dict[str, Any]:
        value = document()
        value["assets"].update(forest="forest.mp4", sparks="sparks.webm")
        value["scenes"][1].update(scene)
        return value

    def published(self, asset: str) -> list[str]:
        folder = self.studio.work / COMPOSITION / "assets" / asset
        return sorted((path.name for path in folder.iterdir()), key=lambda name: int(name[:-5]))

    def test_a_clip_behind_a_scene_plays_with_the_scene(self) -> None:
        self.compose(self.clipped(background_video={"asset": "forest"}))
        self.assertIn(
            '<section id="scene-outro" class="scene"><img class="background clip" '
            'src="assets/forest/1.webp" alt=""><div id="element-outro-0"',
            self.page(),
        )
        self.assertEqual(
            self.nodes()["scene-outro"],
            {
                "id": "scene-outro",
                "motion": [[0, HIDDEN], [60, REST], [80, HIDDEN]],
                "clip": {
                    "folder": "assets/forest",
                    "frames": [[60 + index, 1 + index] for index in range(20)],
                },
            },
        )
        self.assertEqual(self.published("forest"), [f"{n}.webp" for n in range(1, 21)])
        folder = self.studio.work / COMPOSITION / "assets" / "forest"
        self.assertEqual((folder / "7.webp").read_bytes(), picture(Path("forest.mp4"), 7))

    def test_a_video_element_is_placed_timed_and_animated_like_an_image(self) -> None:
        value = self.clipped()
        value["scenes"][0]["elements"][2].update(type="video", asset="sparks", after_end="loop")
        self.compose(value)
        self.assertIn(
            '<img id="element-intro-2" class="element clip" src="assets/sparks/1.webp" alt="" '
            'style="left: 85%; top: 15%"></section>',
            self.page(),
        )
        node = self.nodes()["element-intro-2"]
        looped = [[28 + index, 1 + index % 25] for index in range(32)]
        self.assertEqual(node["clip"], {"folder": "assets/sparks", "frames": looped})
        moved = node["motion"]
        self.compose(document())
        self.assertEqual(moved, self.nodes()["element-intro-2"]["motion"])

    def test_a_clip_holds_its_last_picture_by_default(self) -> None:
        self.clips.frames = 3
        self.compose(self.clipped(background_video={"asset": "forest"}))
        self.assertEqual(self.nodes()["scene-outro"]["clip"]["frames"], [[60, 1], [61, 2], [62, 3]])

    def test_a_clip_shown_twice_is_cut_once_for_its_longest_time_on_screen(self) -> None:
        value = self.clipped(background_video={"asset": "forest"})
        value["scenes"][0]["elements"] += [
            {"type": "video", "asset": "forest", "from_line": "intro-2"},
            {"type": "video", "asset": "sparks", "until_line": "intro-1"},
        ]
        project = self.studio.project(value)
        laid = read(project, self.studio.work)
        self.assertEqual(clip_lengths(project, laid), {"forest": 32, "sparks": 24})
        self.compose(value)
        source = self.studio.source
        self.assertEqual(
            [
                (call[call.index("-i") + 1], call[call.index("-frames:v") + 1])
                for call in self.clips.cut
            ],
            [(str(source / "forest.mp4"), "32"), (str(source / "sparks.webm"), "24")],
        )
        self.assertIn("setpts=PTS-STARTPTS,fps=10:round=up,format=bgra", self.clips.cut[0])

    def test_the_work_directory_keeps_nothing_but_the_composition_and_what_was_played(self) -> None:
        before = {path.name for path in self.studio.work.iterdir()}
        self.compose(self.clipped(background_video={"asset": "forest"}))
        after = {path.name for path in self.studio.work.iterdir()}
        self.assertEqual(after, before | {COMPOSITION, STEPS, CALLS, FOLDER, ACTING})
        self.assertTrue(
            Path(self.clips.cut[0][-1]).is_relative_to(self.studio.work), self.clips.cut[0][-1]
        )

    def test_a_project_without_clips_runs_neither_ffmpeg_nor_ffprobe(self) -> None:
        self.compose()
        self.assertEqual((self.clips.cut, self.clips.probed), ([], []))


class CaptionTest(ComposeTest):
    def test_burned_in_captions_show_every_cue_on_the_timeline(self) -> None:
        self.compose()
        caption = '<div id="caption-{}" class="element caption" style="{}">{}</div>'
        style = "left: 50%; top: 88%; font-size: 2px"
        self.assertIn(
            caption.format(1, style, "Hi, I am Max.")
            + caption.format(2, style, "Max shows you around.")
            + "\n    </div>",
            self.page(),
        )
        nodes = self.nodes()
        self.assertEqual(nodes["caption-1"], {"id": "caption-1", "motion": faded(4, 24)})
        self.assertEqual(nodes["caption-2"]["motion"], faded(28, 52))

    def test_rows_of_a_cue_are_separate_lines(self) -> None:
        value = document()
        value["captions"].update(max_chars_per_line=10, enter=None, exit=None)
        self.compose(value)
        self.assertIn(
            'style="left: 50%; top: 88%; font-size: 2px">Hi, I am\nMax.</div>', self.page()
        )
        self.assertEqual(
            self.nodes()["caption-1"]["motion"], [[0, HIDDEN], [4, REST], [24, HIDDEN]]
        )

    def test_without_burn_in_there_are_no_captions_and_no_word_timings_are_read(self) -> None:
        (self.studio.work / "words.json").unlink()
        value = document()
        value["captions"]["burn_in"] = False
        self.compose(value)
        self.assertNotIn("caption-", self.page())

    def test_caption_text_the_bundled_font_lacks_is_refused(self) -> None:
        value = document()
        value["scenes"][0]["lines"][0]["text"] = "Hi, I am 日."
        self.studio.write_json(
            "words.json",
            {
                "intro-1": {"words": [{"text": "日.", "start": 0, "end": 1}]},
                "intro-2": {"words": []},
            },
        )
        self.assertEqual(
            self.failure(value),
            "line intro-1: caption: '日.' has characters the bundled font Noto Sans lacks: '日'",
        )


class TimelineTest(ComposeTest):
    def test_a_missing_timeline_asks_for_animonio_timeline(self) -> None:
        timeline = self.studio.work / "timeline.json"
        timeline.unlink()
        with self.assertRaises(TimelineError):
            self.compose()
