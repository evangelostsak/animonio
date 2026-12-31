import contextlib
import io
import json
import runpy
import shutil
import sys
import tempfile
import time
import unittest
from collections.abc import Callable, Sequence
from importlib.metadata import version
from pathlib import Path
from typing import Any
from unittest import mock

import yaml
from hypothesis import given
from hypothesis import strategies as st

from animonio import __version__, cli
from animonio.character import sheet
from animonio.character.figure import sheet as figure_sheet
from animonio.character.figure.action import sheet as action_sheet
from animonio.character.figure.action.files import LIBRARY, load_action
from animonio.character.figure.contract import TWO_LEGGED
from animonio.character.figure.files import load_figure
from animonio.character.freeze import freeze
from animonio.character.frozen import verify
from animonio.character.load import load
from animonio.character.recipe import random_recipe
from animonio.environment import frozen
from animonio.generation.client import GenerationError, Progress, Started
from animonio.generation.workflow import Workflow
from animonio.pipeline.run import Console, Request
from animonio.pipeline.stages import STAGES
from animonio.pipeline.stages import Tools as PipelineTools
from animonio.spec import schema
from animonio.spec.engines import Generation
from animonio.spec.models import Voice
from animonio.stages.audio import ffmpeg
from animonio.stages.audio.ffmpeg import FFmpeg, FFmpegError
from animonio.stages.audio.loudness import Loudness
from animonio.stages.compose.inputs import Stores
from animonio.stages.qa import probe
from animonio.stages.qa.probe import ProbeError
from animonio.stages.render.hyperframes import HyperFrames
from animonio.stages.render.port import RenderError
from tests.repository import ROOT
from tests.unit.character.figure.action.bodies import SHELF
from tests.unit.character.figure.glbs import write_figure
from tests.unit.character.samples.drawings import EVERY_LAYER, definition, write_character
from tests.unit.character.samples.kit import recipe, write_style
from tests.unit.character.samples.kit import write_recipe as write_document
from tests.unit.environment.worlds import definition as definition_of_world
from tests.unit.environment.worlds import frozen_world, write_world
from tests.unit.generation.assistant.test_describe import PARTS, PROMPTS
from tests.unit.generation.assistant.test_describe import TEXT as ASKED
from tests.unit.generation.fakes import PROMPT_ID, FakeComfyUI, event, history, image, succeeded
from tests.unit.generation.fakes import Reply as ComfyReply
from tests.unit.generation.painter import Painter
from tests.unit.generation.puppet.rigging import PARTS as RIG_PARTS
from tests.unit.generation.puppet.rigging import FakeRigger, layered, write_brief
from tests.unit.generation.test_studio import WORKFLOWS
from tests.unit.spec.test_generation import brief
from tests.unit.stages.audio.fakes import BROKEN, Recorder
from tests.unit.stages.compose.studio import TIMELINE, Studio, document, write_dummy
from tests.unit.stages.fakes import FakeClips
from tests.unit.stages.lipsync.fakes import FakeRhubarb, absent, answer
from tests.unit.stages.qa.fakes import (
    FakeCapture,
    FakeFFmpeg,
    audio,
    described,
    silences,
)
from tests.unit.stages.qa.fakes import video as stream
from tests.unit.stages.render.fakes import Answer, FakeHyperFrames, progress
from tests.unit.stages.speech.fakes import (
    Converter,
    FakeEngine,
    Reply,
    always,
    closed_port,
    verbose,
    wav,
)

CHARACTERS = ROOT / "characters"
KOKORO = "speaches-ai/Kokoro-82M-v1.0-ONNX"
WHISPER = "Systran/faster-whisper-tiny.en"
RESERVED_ARGUMENTS = {"--", "--help", "--version"}
ENVIRONMENTS_HELP = (
    "--environments DIR the directory that holds the environments (environments/ when left out)"
)
WORKSPACE_HELP = (
    "--workspace DIR the workspace whose actions/, movements/, and situations/ have a name too"
)
EXAMPLES = ROOT / "examples"
SPEECH = Loudness(-22.2, -5.0)
MUSIC = Loudness(-8.5, -0.5)
FINAL = Loudness(-16.0, -1.5)
VOICE = Loudness(-23.0, -6.0)
UNDER = Loudness(-40.5, -20.0)
BETWEEN = Loudness(-37.0, -19.0)
SILENCE = Loudness(-70.0, -float("inf"))
STUDIO = """\
format: {width: 64, height: 48, fps: 10}
voices:
  narrator: {engine: speech, model: kokoro, voice: af_heart}
scenes:
  - id: intro
    lines:
      - {id: intro-1, voice: narrator, text: "Hi, I am Max."}
      - {id: intro-2, voice: narrator, text: "Max shows you around."}
  - id: outro
    min_duration: 2.0
"""
VALID = """\
format: {width: 1920, height: 1080, fps: 30}
voices:
  narrator: {engine: speech, model: kokoro, voice: af_heart}
scenes:
  - id: intro
    lines:
      - {id: l01, voice: narrator, text: "Hi."}
"""


def words(text: str) -> str:
    return " ".join(text.split())


def chat(answer: dict[str, Any]) -> dict[str, Any]:
    return {"model": "qwen3:4b", "message": {"role": "assistant", "content": json.dumps(answer)}}


def run_main(argv: list[str] | None) -> tuple[object, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    code: object
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        try:
            code = cli.main(argv)
        except SystemExit as exit_:
            code = exit_.code
    return code, stdout.getvalue(), stderr.getvalue()


class PackageVersionTest(unittest.TestCase):
    def test_version_matches_distribution_metadata(self) -> None:
        self.assertEqual(__version__, version("animonio"))


class MainTest(unittest.TestCase):
    def test_version_flag_prints_program_and_version(self) -> None:
        code, stdout, stderr = run_main(["--version"])
        self.assertEqual(code, 0)
        self.assertEqual(stdout, f"animonio {__version__}\n")
        self.assertEqual(stderr, "")

    def test_no_arguments_prints_help_and_returns_zero(self) -> None:
        code, stdout, stderr = run_main([])
        self.assertEqual(code, 0)
        self.assertTrue(words(stdout).startswith("usage: animonio [-h] [--version] COMMAND ... "))
        self.assertIn(cli.DESCRIPTION, words(stdout))
        self.assertEqual(stderr, "")

    def test_help_flag_prints_help_and_exits_zero(self) -> None:
        code, stdout, _ = run_main(["--help"])
        self.assertEqual(code, 0)
        self.assertIn(cli.DESCRIPTION, words(stdout))
        self.assertIn("--version", stdout)

    def test_help_lists_every_command_with_its_purpose(self) -> None:
        _, stdout, _ = run_main(["--help"])
        listed = words(stdout)
        self.assertIn("validate check a project file and report every error with its path", listed)
        self.assertIn("schema write the JSON Schema of the project file format", listed)
        self.assertIn("speak speak every line of a project file into its take", listed)
        self.assertIn("timeline lay out every line and scene from the takes", listed)
        self.assertIn(
            "captions time every word of every take and write SRT and WebVTT captions", listed
        )
        self.assertIn(
            "lipsync time the mouth shapes of every line a cutout or puppet speaks", listed
        )
        self.assertIn(
            "compose write the HTML composition that the renderer turns into frames", listed
        )
        self.assertIn("video render the composition into a silent H.264 video", listed)
        self.assertIn(
            "mix mix the takes and all other sounds into one track at the target loudness", listed
        )
        self.assertIn(
            "verify check a rendered video against its project and report every finding", listed
        )
        self.assertIn(
            "sheet write a contact sheet with a thumbnail, the text, and the times of every line",
            listed,
        )
        self.assertIn(
            "render run every stage from the project file to a verified MP4 with captions, "
            "a poster, and a report",
            listed,
        )
        self.assertIn(
            "character describe, build, generate, validate, review, and freeze characters", listed
        )
        self.assertIn("action validate and review the actions of 3D characters", listed)
        self.assertIn("situation validate the situations of 3D characters", listed)
        self.assertIn("environment validate and freeze the environments of scenes", listed)
        self.assertIn(
            "generate run an image generation workflow on ComfyUI and download its images", listed
        )

    def test_render_help_describes_its_arguments(self) -> None:
        _, renderer, _ = run_main(["render", "--help"])
        described = words(renderer)
        self.assertTrue(
            described.startswith(
                "usage: animonio render [-h] --engines FILE --characters DIR --work DIR "
                "--workers N --output FILE [--from STAGE] [--environments DIR] [--workspace DIR] "
                "project "
            )
        )
        self.assertIn(ENVIRONMENTS_HELP, described)
        self.assertIn(WORKSPACE_HELP, described)
        self.assertIn("project the project file", described)
        self.assertIn("--engines FILE the engines file", described)
        self.assertIn("--characters DIR the directory that holds the characters", described)
        self.assertIn(
            "--work DIR the work directory that holds the output, stamp, and log of every stage",
            described,
        )
        self.assertIn(
            "--workers N the number of browsers that render frames in parallel", described
        )
        self.assertIn(
            "--output FILE the MP4 file to deliver, with its captions, poster, and report next "
            "to it",
            described,
        )
        self.assertIn(
            "--from STAGE run this stage and every later one even when unchanged: validate, "
            "speak, align, lip-sync, timeline, compose, mix, render, mux, verify",
            described,
        )

    def test_command_help_describes_its_arguments(self) -> None:
        _, validate, _ = run_main(["validate", "--help"])
        _, schema, _ = run_main(["schema", "--help"])
        described = words(validate)
        self.assertTrue(
            described.startswith(
                "usage: animonio validate [-h] --characters DIR [--environments DIR] "
                "[--workspace DIR] project "
            )
        )
        self.assertIn(ENVIRONMENTS_HELP, described)
        self.assertIn(WORKSPACE_HELP, described)
        self.assertIn("project the project file", described)
        self.assertIn("--characters DIR the directory that holds the characters", described)
        self.assertTrue(words(schema).startswith("usage: animonio schema [-h] --output OUTPUT "))
        self.assertIn("--output OUTPUT the schema file to write", words(schema))
        _, speak, _ = run_main(["speak", "--help"])
        described = words(speak)
        self.assertTrue(
            described.startswith("usage: animonio speak [-h] --engines FILE --work DIR project ")
        )
        self.assertIn("project the project file", described)
        self.assertIn("--engines FILE the engines file", described)
        self.assertIn(
            "--work DIR the work directory that holds the take cache and the takes", described
        )
        _, timeline, _ = run_main(["timeline", "--help"])
        described = words(timeline)
        self.assertTrue(described.startswith("usage: animonio timeline [-h] --work DIR project "))
        self.assertIn("project the project file", described)
        self.assertIn(
            "--work DIR the work directory that holds the takes and the timeline", described
        )
        _, captions, _ = run_main(["captions", "--help"])
        described = words(captions)
        self.assertTrue(
            described.startswith("usage: animonio captions [-h] --engines FILE --work DIR project ")
        )
        self.assertIn("project the project file", described)
        self.assertIn("--engines FILE the engines file", described)
        self.assertIn(
            "--work DIR the work directory that holds the takes, the timeline, and the captions",
            described,
        )
        _, lipsync, _ = run_main(["lipsync", "--help"])
        described = words(lipsync)
        self.assertTrue(
            described.startswith(
                "usage: animonio lipsync [-h] --characters DIR --work DIR project "
            )
        )
        self.assertIn("project the project file", described)
        self.assertIn("--characters DIR the directory that holds the characters", described)
        self.assertIn(
            "--work DIR the work directory that holds the takes and the mouth cues", described
        )
        _, composer, _ = run_main(["compose", "--help"])
        described = words(composer)
        self.assertTrue(
            described.startswith(
                "usage: animonio compose [-h] --characters DIR --work DIR [--environments DIR] "
                "[--workspace DIR] project "
            )
        )
        self.assertIn(ENVIRONMENTS_HELP, described)
        self.assertIn(WORKSPACE_HELP, described)
        self.assertIn("project the project file", described)
        self.assertIn("--characters DIR the directory that holds the characters", described)
        self.assertIn(
            "--work DIR the work directory that holds the timeline, the cues, and the composition",
            described,
        )
        _, video, _ = run_main(["video", "--help"])
        described = words(video)
        self.assertTrue(
            described.startswith("usage: animonio video [-h] --workers N --work DIR project ")
        )
        self.assertIn("project the project file", described)
        self.assertIn(
            "--workers N the number of browsers that render frames in parallel", described
        )
        self.assertIn(
            "--work DIR the work directory that holds the timeline, the composition, and the video",
            described,
        )

    def test_mix_verify_and_sheet_help_describes_their_arguments(self) -> None:
        _, mixer, _ = run_main(["mix", "--help"])
        described = words(mixer)
        self.assertTrue(described.startswith("usage: animonio mix [-h] --work DIR project "))
        self.assertIn("project the project file", described)
        self.assertIn(
            "--work DIR the work directory that holds the takes, the timeline, the stems, "
            "and the mix",
            described,
        )
        _, checker, _ = run_main(["verify", "--help"])
        described = words(checker)
        self.assertTrue(
            described.startswith("usage: animonio verify [-h] --work DIR video project ")
        )
        self.assertIn("video the MP4 file to check project the project file", described)
        self.assertIn(
            "--work DIR the work directory that holds the timeline, the stems, and the composition",
            described,
        )
        _, reviewer, _ = run_main(["sheet", "--help"])
        described = words(reviewer)
        self.assertTrue(
            described.startswith(
                "usage: animonio sheet [-h] --work DIR --output FILE video project "
            )
        )
        self.assertIn(
            "video the MP4 file to take the thumbnails from project the project file", described
        )
        self.assertIn("--output FILE the SVG file to write", described)
        self.assertIn(
            "--work DIR the work directory that holds the timeline and receives the thumbnails",
            described,
        )

    def test_character_help_lists_every_action_and_its_arguments(self) -> None:
        _, actions, _ = run_main(["character", "--help"])
        listed = words(actions)
        self.assertTrue(listed.startswith("usage: animonio character [-h] ACTION ... "))
        self.assertIn("validate check a character against the character contract", listed)
        self.assertIn(
            "sheet write a contact sheet of every mouth, eye state, pose, and brow, or of every "
            "view, expression, hand shape, device, and joint of a 3D character freeze",
            listed,
        )
        self.assertIn("freeze store the next immutable character version", listed)
        _, sheet, _ = run_main(["character", "sheet", "--help"])
        described = words(sheet)
        self.assertTrue(
            described.startswith(
                "usage: animonio character sheet [-h] --characters DIR --output FILE ID "
            )
        )
        self.assertIn("ID the character id", described)
        self.assertIn("--characters DIR the directory that holds the characters", described)
        self.assertIn("--output FILE the SVG file to write", described)
        for action in ("validate", "freeze"):
            with self.subTest(action=action):
                _, usage, _ = run_main(["character", action, "--help"])
                self.assertTrue(
                    words(usage).startswith(
                        f"usage: animonio character {action} [-h] --characters DIR ID "
                    )
                )

    def test_action_help_lists_both_commands_and_their_arguments(self) -> None:
        _, actions, _ = run_main(["action", "--help"])
        listed = words(actions)
        self.assertTrue(listed.startswith("usage: animonio action [-h] ACTION ... "))
        self.assertIn(
            "validate check an action against the bones, their limits, and its own times sheet "
            "write a row of frames from the front and one from the side",
            listed,
        )
        named = "NAME the name of an action, or the path of a .yml file"
        _, validate, _ = run_main(["action", "validate", "--help"])
        self.assertTrue(
            words(validate).startswith(
                "usage: animonio action validate [-h] [--workspace DIR] NAME "
            )
        )
        self.assertIn(named, words(validate))
        self.assertIn(WORKSPACE_HELP, words(validate))
        _, drawer, _ = run_main(["action", "sheet", "--help"])
        described = words(drawer)
        self.assertTrue(
            described.startswith(
                "usage: animonio action sheet [-h] --characters DIR --character ID --output FILE "
                "[--workspace DIR] NAME "
            )
        )
        for part in (
            named,
            WORKSPACE_HELP,
            "--characters DIR the directory that holds the characters",
            "--character ID the 3D character that plays the action",
            "--output FILE the SVG file to write",
        ):
            with self.subTest(part=part):
                self.assertIn(part, described)

    def test_situation_help_describes_its_arguments(self) -> None:
        _, actions, _ = run_main(["situation", "--help"])
        listed = words(actions)
        self.assertTrue(listed.startswith("usage: animonio situation [-h] ACTION ... "))
        self.assertIn(
            "validate check a situation and its small movements for every skeleton", listed
        )
        _, validate, _ = run_main(["situation", "validate", "--help"])
        described = words(validate)
        self.assertTrue(
            described.startswith("usage: animonio situation validate [-h] [--workspace DIR] NAME ")
        )
        self.assertIn(WORKSPACE_HELP, described)
        self.assertIn("NAME the name of a situation", described)

    def test_build_and_random_help_describes_their_arguments(self) -> None:
        _, actions, _ = run_main(["character", "--help"])
        listed = words(actions)
        self.assertIn(
            "build assemble the layers of a character from its recipe and the parts", listed
        )
        self.assertIn("random write a recipe of parts picked at random", listed)
        _, builder, _ = run_main(["character", "build", "--help"])
        described = words(builder)
        self.assertTrue(
            described.startswith(
                "usage: animonio character build [-h] --characters DIR --parts DIR ID "
            )
        )
        self.assertIn("ID the character id", described)
        self.assertIn("--characters DIR the directory that holds the characters", described)
        self.assertIn("--parts DIR the parts library, one folder per style", described)
        _, roller, _ = run_main(["character", "random", "--help"])
        described = words(roller)
        self.assertTrue(
            described.startswith(
                "usage: animonio character random [-h] --characters DIR --parts DIR --seed N "
                "--voice ENGINE/MODEL/VOICE ID "
            )
        )
        self.assertIn("--seed N the seed of the random choices", described)
        self.assertIn("--voice ENGINE/MODEL/VOICE the default voice of the character", described)

    def test_generate_pick_and_variants_help_describes_their_arguments(self) -> None:
        _, actions, _ = run_main(["character", "--help"])
        listed = words(actions)
        self.assertIn(
            "generate draw candidate base images of a character from its generation.yml", listed
        )
        self.assertIn("pick pick a candidate as the base of a generated character", listed)
        self.assertIn(
            "variants make every layer of a generated character from its picked base", listed
        )
        _, drawer, _ = run_main(["character", "generate", "--help"])
        described = words(drawer)
        self.assertTrue(
            described.startswith(
                "usage: animonio character generate [-h] --characters DIR --engines FILE "
                "--workflows DIR --seed N ID "
            )
        )
        self.assertIn("--engines FILE the engines file", described)
        self.assertIn("--workflows DIR the directory that holds the workflows", described)
        self.assertIn("--seed N the seed of the first candidate", described)
        for action in ("generate", "pick", "variants"):
            with self.subTest(action=action):
                _, usage, _ = run_main(["character", action, "--help"])
                self.assertIn("ID the character id", words(usage))
                self.assertIn(
                    "--characters DIR the directory that holds the characters", words(usage)
                )
        _, picker, _ = run_main(["character", "pick", "--help"])
        described = words(picker)
        self.assertTrue(
            described.startswith(
                "usage: animonio character pick [-h] --characters DIR ID CANDIDATE "
            )
        )
        self.assertIn("CANDIDATE the number of the candidate", described)
        _, maker, _ = run_main(["character", "variants", "--help"])
        described = words(maker)
        self.assertTrue(
            described.startswith(
                "usage: animonio character variants [-h] --characters DIR --engines FILE "
                "--workflows DIR --seed N [--only LAYER] ID "
            )
        )
        self.assertIn("--seed N the seed of every edit", described)
        self.assertIn(
            "--only LAYER a variant layer to make again, once per layer, such as mouth/d",
            described,
        )

    def test_describe_and_accept_help_describes_their_arguments(self) -> None:
        _, actions, _ = run_main(["character", "--help"])
        listed = words(actions)
        self.assertIn("describe suggest a recipe or generation brief from your own words", listed)
        self.assertIn(
            "accept write the suggestion of a character to recipe.yml or generation.yml", listed
        )
        _, describer, _ = run_main(["character", "describe", "--help"])
        described = words(describer)
        self.assertTrue(
            described.startswith(
                "usage: animonio character describe [-h] --characters DIR --engines FILE "
                "--kind {recipe,generation} --seed N --voice ENGINE/MODEL/VOICE [--parts DIR] "
                "[--canvas WIDTHxHEIGHT] [--candidates N] ID TEXT "
            )
        )
        for line in (
            "ID the character id",
            "TEXT your description of the character",
            "--characters DIR the directory that holds the characters",
            "--engines FILE the engines file",
            "--kind {recipe,generation} what to suggest",
            "--seed N the seed of the first answer",
            "--voice ENGINE/MODEL/VOICE the default voice of the character",
            (
                "--parts DIR the parts library, one folder per style; only and always with "
                "--kind recipe"
            ),
            (
                "--canvas WIDTHxHEIGHT the size of the candidates and every layer; only and "
                "always with --kind generation"
            ),
            (
                "--candidates N the number of candidate base images; only and always with "
                "--kind generation"
            ),
        ):
            with self.subTest(line=line):
                self.assertIn(line, described)
        _, accepter, _ = run_main(["character", "accept", "--help"])
        described = words(accepter)
        self.assertTrue(
            described.startswith("usage: animonio character accept [-h] --characters DIR ID ")
        )
        self.assertIn("--characters DIR the directory that holds the characters", described)
        self.assertIn("ID the character id", described)

    def test_generate_help_describes_its_arguments(self) -> None:
        _, generator, _ = run_main(["generate", "--help"])
        described = words(generator)
        self.assertTrue(
            described.startswith(
                "usage: animonio generate [-h] --engines FILE --workflow FILE --seed N "
                "[--input NAME=VALUE] --output DIR "
            )
        )
        self.assertIn("--engines FILE the engines file", described)
        self.assertIn(
            "--workflow FILE the workflow declaration, next to its API-format graph", described
        )
        self.assertIn("--seed N the seed of every noise node", described)
        self.assertIn("--input NAME=VALUE a value of the workflow, once per input", described)
        self.assertIn("--output DIR the directory that receives the images", described)

    def test_abbreviated_option_is_rejected(self) -> None:
        code, _, stderr = run_main(["--vers"])
        self.assertEqual(code, 2)
        self.assertIn("unrecognized arguments: --vers", stderr)

    def test_none_argv_reads_process_arguments(self) -> None:
        with mock.patch.object(sys, "argv", ["animonio", "--version"]):
            code, stdout, _ = run_main(None)
        self.assertEqual(code, 0)
        self.assertEqual(stdout, f"animonio {__version__}\n")

    @given(
        st.text(min_size=1).filter(
            lambda arg: arg not in RESERVED_ARGUMENTS and not arg.startswith("-h")
        )
    )
    def test_any_other_argument_is_a_usage_error(self, argument: str) -> None:
        code, stdout, stderr = run_main([argument])
        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertTrue(stderr.startswith("usage: animonio"))


class ValidateTest(unittest.TestCase):
    directory: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)

    def project(self, text: str) -> Path:
        path = self.directory / "project.yml"
        path.write_text(text, encoding="utf-8")
        return path

    def validate(self, path: Path) -> tuple[object, str, str]:
        return run_main(["validate", "--characters", str(self.directory), str(path)])

    def test_a_valid_project_is_reported_valid(self) -> None:
        path = self.project(VALID)
        self.assertEqual(self.validate(path), (0, f"{path}: valid\n", ""))

    def test_characters_are_checked_after_they_are_known_to_be_frozen(self) -> None:
        directory = write_figure(self.directory, "doll")
        shown = "{type: character, character: ann, acts: [{action: dance}, {expression: odd}]}"
        path = self.project(
            f"{VALID}    elements: [{shown}]\n"
            "characters: {ann: {ref: doll@v1, voice: narrator}}\n"
        )
        missing = f"{directory / 'v1'}: is missing, so doll@v1 is not frozen\n"
        self.assertEqual(self.validate(path), (1, "", missing))
        run_main(["character", "freeze", "--characters", str(self.directory), "doll"])
        actions = "celebrate, idle, jump, point, run, sit, walk, wave"
        feelings = "afraid, determined, happy, neutral, sad, surprised"
        act = f"{path}: scenes[0].elements[0].acts"
        self.assertEqual(
            self.validate(path),
            (
                1,
                "",
                (
                    f"{act}[0].action: unknown action 'dance', expected one of: {actions}\n"
                    f"{act}[1].expression: unknown expression 'odd', expected one of: {feelings}\n"
                ),
            ),
        )
        self.project(path.read_text("utf-8").replace("dance", "wave").replace("odd", "sad"))
        self.assertEqual(self.validate(path), (0, f"{path}: valid\n", ""))

    def test_the_files_of_a_workspace_have_a_name_and_are_checked_like_the_project(self) -> None:
        write_figure(self.directory, "doll")
        run_main(["character", "freeze", "--characters", str(self.directory), "doll"])
        shown = "{type: character, character: ann, acts: [{action: shrug}]}"
        path = self.project(
            f"{VALID}    elements: [{shown}]\n    situations: [{{holds: [proud]}}]\n"
            "characters: {ann: {ref: doll@v1, voice: narrator}}\n"
        )
        code, _, stderr = self.validate(path)
        self.assertEqual((code, len(stderr.splitlines())), (1, 2))
        space = self.directory / "space"
        shutil.copytree(EXAMPLES, space)
        argv = ["validate", "--characters", str(self.directory), "--workspace", str(space)]
        self.assertEqual(run_main([*argv, str(path)]), (0, f"{path}: valid\n", ""))
        shrug = space / "actions" / "two-legged" / "shrug.yml"
        shrug.write_text(
            shrug.read_text("utf-8").replace("head: {x: 4}", "head: {x: 40}"), encoding="utf-8"
        )
        proud = space / "situations" / "two-legged" / "proud.yml"
        proud.write_text(proud.read_text("utf-8") + "shine: 1\n", encoding="utf-8")
        self.assertEqual(
            run_main([*argv, str(path)]),
            (
                1,
                "",
                (
                    f"{shrug}: poses[1].turns.head.x: 40 is beyond the limits -25 to 25\n"
                    f"{proud}: shine: is not a known field\n"
                ),
            ),
        )

    def test_a_workspace_has_to_be_a_folder(self) -> None:
        missing = self.directory / "mine"
        argv = ["validate", "--characters", "c", "--workspace", str(missing), "p.yml"]
        code, _, stderr = run_main(argv)
        self.assertEqual(code, 2)
        self.assertIn(f"argument --workspace: '{missing}' is no folder\n", stderr)

    def test_an_invalid_project_prints_its_problem_and_returns_one(self) -> None:
        path = self.project(VALID.replace("fps: 30", "fps: 0"))
        code, stdout, stderr = self.validate(path)
        self.assertEqual((code, stdout), (1, ""))
        self.assertEqual(
            stderr, f"{path}: format.fps: Input should be greater than or equal to 1\n"
        )

    def test_every_problem_is_printed_on_its_own_line(self) -> None:
        document = VALID.replace("voice: narrator, text", "voice: host, text")
        path = self.project(document + "  - id: intro\n    min_duration: 1\n")
        _, _, stderr = self.validate(path)
        self.assertEqual(
            [line.removeprefix(f"{path}: ") for line in stderr.splitlines()],
            [
                "scenes[0].lines[0].voice: unknown voice 'host', expected one of: narrator",
                "scenes[1].id: scene id 'intro' is already used at scenes[0].id",
            ],
        )
        self.assertTrue(all(line.startswith(f"{path}: ") for line in stderr.splitlines()))

    def test_a_missing_project_file_is_reported(self) -> None:
        path = self.directory / "missing.yml"
        code, _, stderr = self.validate(path)
        self.assertEqual(
            (code, stderr), (1, f"{path}: cannot be read: No such file or directory\n")
        )

    def test_a_clip_that_shows_no_video_is_reported_with_its_asset(self) -> None:
        (self.directory / "forest.mp4").write_bytes(b"video")
        path = self.project(
            f"{VALID}  - id: walk\n    min_duration: 1\n    background_video: {{asset: forest}}\n"
            "assets: {forest: forest.mp4}\n"
        )
        fake = FakeClips({"forest.mp4": None})
        with mock.patch.object(probe, "run", fake.ffprobe):
            self.assertEqual(
                self.validate(path),
                (1, "", f"{path}: assets.forest: 'forest.mp4' holds no video\n"),
            )
            fake.codecs["forest.mp4"] = "h264"
            self.assertEqual(self.validate(path), (0, f"{path}: valid\n", ""))
        self.assertEqual(fake.probed[0][-1], str(self.directory / "forest.mp4"))

    def test_a_sound_that_cannot_be_heard_is_reported_with_its_asset(self) -> None:
        (self.directory / "wind.ogg").write_bytes(b"OggS")
        path = self.project(f"{VALID}    ambience: {{asset: wind}}\nassets: {{wind: wind.ogg}}\n")
        fake = FakeClips({"wind.ogg": None})
        with mock.patch.object(probe, "run", fake.ffprobe):
            self.assertEqual(
                self.validate(path),
                (1, "", f"{path}: assets.wind: 'wind.ogg' holds no sound\n"),
            )
            fake.codecs["wind.ogg"] = "vorbis"
            self.assertEqual(self.validate(path), (0, f"{path}: valid\n", ""))
        self.assertEqual(fake.probed[0][-1], str(self.directory / "wind.ogg"))

    def test_a_camera_that_shows_more_than_the_environment_is_reported(self) -> None:
        worlds = self.directory / "worlds"
        path = self.project(
            f"{VALID}    environment: meadow@v1\n    camera: [{{show: [mill], frame: close}}]\n"
        )
        argv = ["validate", "--characters", str(self.directory), "--environments", str(worlds)]
        missing = f"{worlds / 'meadow' / 'v1'}: is missing, so meadow@v1 is not frozen\n"
        self.assertEqual(run_main([*argv, str(path)]), (1, "", missing))
        frozen_world(worlds, "meadow")
        self.assertEqual(run_main([*argv, str(path)]), (0, f"{path}: valid\n", ""))
        edges = {"left": 2.5, "right": 3.5, "back": 5, "front": 1.5, "top": 5}
        frozen_world(worlds, "yard", definition_of_world(edges=edges))
        self.project(path.read_text("utf-8").replace("meadow", "yard"))
        code, stdout, stderr = run_main([*argv, str(path)])
        self.assertEqual((code, stdout), (1, ""))
        self.assertRegex(
            stderr,
            rf"^{path}: scenes\[0\]\.camera: scene intro: 0\.00 s after its start the camera shows "
            r"\d\.\d\d m beyond the right edge of yard@v1\n$",
        )

    def test_validate_needs_the_characters_and_a_project_and_rejects_abbreviations(self) -> None:
        for argv, missing in (
            (["validate"], "--characters, project"),
            (["validate", "--chars", "x"], "--characters"),
            (["validate", "--characters", "x"], "project"),
        ):
            with self.subTest(argv=argv):
                code, _, stderr = run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn(f"the following arguments are required: {missing}\n", stderr)


class SchemaCommandTest(unittest.TestCase):
    def test_schema_writes_the_project_schema_to_the_output(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "project.schema.json"
            code, stdout, _ = run_main(["schema", "--output", str(output)])
            self.assertEqual((code, stdout), (0, ""))
            self.assertEqual(output.read_text(encoding="utf-8"), schema.render())

    def test_schema_needs_an_output_and_rejects_abbreviations(self) -> None:
        for argv in (["schema"], ["schema", "--out", "x.json"]):
            with self.subTest(argv=argv):
                code, _, stderr = run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn("the following arguments are required: --output", stderr)


class SpeakCommandTest(unittest.TestCase):
    directory: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        self.project = self.directory / "project.yml"
        self.project.write_text(VALID, encoding="utf-8")

    def engines(self, url: str) -> Path:
        path = self.directory / "engines.yml"
        path.write_text(
            f"engines:\n  speech: {{url: '{url}', timeout: 5, models: {{kokoro: {KOKORO}}}}}\n",
            encoding="utf-8",
        )
        return path

    def command(self, engines: Path) -> tuple[object, str, str]:
        work = self.directory / "work"
        return run_main(
            ["speak", "--engines", str(engines), "--work", str(work), str(self.project)]
        )

    def test_speak_writes_every_take_and_reports_how_many_were_synthesised(self) -> None:
        manifest = self.directory / "work" / "takes.json"
        with FakeEngine() as fake:
            first = self.command(self.engines(fake.url))
        self.assertEqual(first, (0, f"{manifest}: 1 synthesised, 0 from the cache\n", ""))
        self.assertEqual(
            json.loads(manifest.read_text(encoding="utf-8"))["l01"]["take"], "takes/l01.wav"
        )
        again = self.command(self.engines(f"http://127.0.0.1:{closed_port()}"))
        self.assertEqual(again, (0, f"{manifest}: 0 synthesised, 1 from the cache\n", ""))

    def test_a_recording_is_read_from_the_project_directory_without_an_engine(self) -> None:
        (self.directory / "hi.wav").write_bytes(b"RIFF")
        self.project.write_text(
            VALID.replace("voice: narrator,", "recording: {file: hi.wav, by: ann},")
            + "people: {ann: {name: Ann Miller, agreed_to: My videos.}}\n",
            encoding="utf-8",
        )
        engines = self.engines(f"http://127.0.0.1:{closed_port()}")
        manifest = self.directory / "work" / "takes.json"
        converter = Converter(Loudness(-23.0, -9.0), (900, -900))
        with mock.patch.object(ffmpeg, "run", converter):
            spoken = self.command(engines)
        said = f"{manifest}: 0 synthesised, 0 from the cache, 1 recorded\n"
        self.assertEqual(spoken, (0, said, ""))
        self.assertEqual(converter.calls[0][1], str(self.directory / "hi.wav"))
        with mock.patch.object(ffmpeg, "run", Recorder([], broken="-filter_complex")):
            broken = self.command(engines)
        failed = f"{self.project}: line l01: recording hi.wav: {BROKEN}\n"
        self.assertEqual(broken, (1, "", failed))

    def test_an_invalid_engines_file_is_reported_with_its_path(self) -> None:
        engines = self.engines("speech:8000")
        self.assertEqual(
            self.command(engines),
            (
                1,
                "",
                (
                    f"{engines}: engines.speech.url: must be a plain http URL without a query, "
                    "such as http://speech:8000\n"
                ),
            ),
        )

    def test_project_and_voice_problems_are_reported_with_the_project_path(self) -> None:
        engines = self.engines("http://speech:8000")
        for text, problem in (
            (
                VALID.replace("fps: 30", "fps: 0"),
                "format.fps: Input should be greater than or equal to 1",
            ),
            (
                VALID.replace("model: kokoro", "model: piper"),
                "voices.narrator.model: unknown model 'piper', expected one of: kokoro",
            ),
        ):
            with self.subTest(problem=problem):
                self.project.write_text(text, encoding="utf-8")
                self.assertEqual(self.command(engines), (1, "", f"{self.project}: {problem}\n"))

    def test_a_failed_take_is_reported_with_the_project_path(self) -> None:
        url = f"http://127.0.0.1:{closed_port()}"
        self.assertEqual(
            self.command(self.engines(url)),
            (
                1,
                "",
                (
                    f"{self.project}: line l01: voice 'narrator' at {url}: "
                    "cannot reach the engine: Connection refused\n"
                ),
            ),
        )

    def test_speak_needs_engines_work_and_a_project_and_rejects_abbreviations(self) -> None:
        for argv, missing in (
            (["speak"], "--engines, --work, project"),
            (["speak", "--eng", "e.yml", "--work", "w", "p.yml"], "--engines"),
        ):
            with self.subTest(argv=argv):
                code, _, stderr = run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn(f"the following arguments are required: {missing}", stderr)


class TimelineCommandTest(unittest.TestCase):
    directory: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        self.project = self.directory / "project.yml"
        self.project.write_text(VALID, encoding="utf-8")
        self.work = self.directory / "work"

    def command(self) -> tuple[object, str, str]:
        return run_main(["timeline", "--work", str(self.work), str(self.project)])

    def takes(self, duration: float) -> None:
        self.work.mkdir(exist_ok=True)
        manifest = {"l01": {"take": "takes/l01.wav", "duration": duration}}
        (self.work / "takes.json").write_text(json.dumps(manifest), encoding="utf-8")

    def test_timeline_writes_the_frames_and_names_the_first_changed_scene(self) -> None:
        timeline = self.work / "timeline.json"
        self.takes(1.0)
        self.assertEqual(
            self.command(), (0, f"{timeline}: 54 frames at 30 fps, scene intro changed first\n", "")
        )
        self.assertEqual(json.loads(timeline.read_text(encoding="utf-8"))["frames"], 54)
        self.assertEqual(
            self.command(), (0, f"{timeline}: 54 frames at 30 fps, no scene changed\n", "")
        )

    def test_a_damaged_timeline_is_replaced_and_an_unreadable_one_fails(self) -> None:
        timeline = self.work / "timeline.json"
        self.takes(1.0)
        timeline.write_text("{", encoding="utf-8")
        replaced = "replaced a damaged timeline.json, scene intro changed first"
        self.assertEqual(self.command(), (0, f"{timeline}: 54 frames at 30 fps, {replaced}\n", ""))
        timeline.chmod(0)
        self.assertEqual(
            self.command(),
            (1, "", f"{self.project}: {timeline} cannot be read: Permission denied\n"),
        )

    def test_project_problems_and_missing_takes_are_reported_with_the_project_path(
        self,
    ) -> None:
        manifest = self.work / "takes.json"
        self.assertEqual(
            self.command(),
            (
                1,
                "",
                f"{self.project}: no take in {manifest} for l01; run animonio speak first\n",
            ),
        )
        self.project.write_text(VALID.replace("fps: 30", "fps: 0"), encoding="utf-8")
        self.assertEqual(
            self.command(),
            (1, "", f"{self.project}: format.fps: Input should be greater than or equal to 1\n"),
        )

    def test_timeline_needs_work_and_a_project_and_rejects_abbreviations(self) -> None:
        for argv, missing in (
            (["timeline"], "--work, project"),
            (["timeline", "--wo", "w", "p.yml"], "--work"),
        ):
            with self.subTest(argv=argv):
                code, _, stderr = run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn(f"the following arguments are required: {missing}", stderr)


class CaptionsCommandTest(unittest.TestCase):
    directory: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        self.project = self.directory / "project.yml"
        self.project.write_text(VALID, encoding="utf-8")
        self.work = self.directory / "work"
        (self.work / "takes").mkdir(parents=True)
        (self.work / "takes" / "l01.wav").write_bytes(wav((0, 900, -900, 0)))
        manifest = {"l01": {"take": "takes/l01.wav", "duration": 1.0}}
        (self.work / "takes.json").write_text(json.dumps(manifest), encoding="utf-8")
        timeline = {
            "fps": 30,
            "frames": 54,
            "scenes": [
                {
                    "id": "intro",
                    "start": 0,
                    "end": 54,
                    "lines": [{"id": "l01", "start": 12, "end": 42}],
                }
            ],
        }
        (self.work / "timeline.json").write_text(json.dumps(timeline), encoding="utf-8")

    def engines(self, url: str, transcription: str = "{engine: speech, model: whisper}") -> Path:
        path = self.directory / "engines.yml"
        path.write_text(
            f"engines:\n  speech: {{url: '{url}', timeout: 5, models: {{whisper: {WHISPER}}}}}\n"
            f"transcription: {transcription}\n",
            encoding="utf-8",
        )
        return path

    def command(self, engines: Path) -> tuple[object, str, str]:
        return run_main(
            ["captions", "--engines", str(engines), "--work", str(self.work), str(self.project)]
        )

    def test_captions_are_written_and_transcripts_come_from_the_cache_next_time(self) -> None:
        written = f"{self.work / 'captions.srt'}, {self.work / 'captions.vtt'}"
        with FakeEngine(always(Reply(200, verbose((" Hi.", 0.0, 1.0))))) as fake:
            first = self.command(self.engines(fake.url))
        self.assertEqual(first, (0, f"{written}: 1 transcribed, 0 from the cache\n", ""))
        self.assertEqual(
            (self.work / "captions.srt").read_text(encoding="utf-8"),
            "1\n00:00:00,400 --> 00:00:01,400\nHi.\n",
        )
        again = self.command(self.engines(f"http://127.0.0.1:{closed_port()}"))
        self.assertEqual(again, (0, f"{written}: 0 transcribed, 1 from the cache\n", ""))

    def test_a_likely_bad_take_is_reported_without_failing_the_run(self) -> None:
        with FakeEngine(always(Reply(200, verbose((" Bye.", 0.0, 1.0))))) as fake:
            code, _, stderr = self.command(self.engines(fake.url))
        self.assertEqual(
            (code, stderr),
            (
                0,
                (
                    f"{self.project}: line l01: likely bad take, word error rate 1.00 above 0.30, "
                    "heard 'Bye.'\n"
                ),
            ),
        )

    def test_engines_file_problems_are_reported_with_the_engines_path(self) -> None:
        for transcription, problem in (
            ("null", "transcription: is required to time the words of the takes"),
            (
                "{engine: speech, model: large}",
                "transcription.model: unknown model 'large', expected one of: whisper",
            ),
            ("{engine: speech}", "transcription.model: is required"),
        ):
            with self.subTest(problem=problem):
                engines = self.engines("http://speech:8000", transcription)
                self.assertEqual(self.command(engines), (1, "", f"{engines}: {problem}\n"))

    def test_project_run_and_engine_problems_are_reported_with_the_project_path(self) -> None:
        url = f"http://127.0.0.1:{closed_port()}"
        engines = self.engines(url)
        self.assertEqual(
            self.command(engines),
            (
                1,
                "",
                (
                    f"{self.project}: line l01: transcription at {url}: "
                    "cannot reach the engine: Connection refused\n"
                ),
            ),
        )
        (self.work / "timeline.json").unlink()
        self.assertEqual(
            self.command(engines),
            (
                1,
                "",
                (
                    f"{self.project}: no timeline in {self.work / 'timeline.json'} for l01; "
                    "run animonio timeline first\n"
                ),
            ),
        )
        self.project.write_text(VALID.replace("fps: 30", "fps: 0"), encoding="utf-8")
        self.assertEqual(
            self.command(engines),
            (1, "", f"{self.project}: format.fps: Input should be greater than or equal to 1\n"),
        )

    def test_captions_need_engines_work_and_a_project_and_reject_abbreviations(self) -> None:
        for argv, missing in (
            (["captions"], "--engines, --work, project"),
            (["captions", "--eng", "e.yml", "--work", "w", "p.yml"], "--engines"),
        ):
            with self.subTest(argv=argv):
                code, _, stderr = run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn(f"the following arguments are required: {missing}", stderr)


class LipsyncCommandTest(unittest.TestCase):
    directory: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        self.store = self.directory / "characters"
        write_character(self.store, "max", definition(), EVERY_LAYER)
        freeze(load(self.store, "max"))
        self.project = self.directory / "project.yml"
        self.project.write_text(
            VALID.replace("voice: narrator, text", "speaker: max, text")
            + "characters:\n  max: {ref: max@v1, voice: narrator}\n",
            encoding="utf-8",
        )
        self.work = self.directory / "work"
        (self.work / "takes").mkdir(parents=True)
        (self.work / "takes" / "l01.wav").write_bytes(b"take")
        self.fake = FakeRhubarb(self.directory / "bin")
        self.fake.plan(default=answer((0.0, 0.5, "X")))

    def command(self) -> tuple[object, str, str]:
        return run_main(
            [
                "lipsync",
                "--characters",
                str(self.store),
                "--work",
                str(self.work),
                str(self.project),
            ]
        )

    def test_mouth_cues_are_written_and_come_from_the_cache_next_time(self) -> None:
        cues = self.work / "cues"
        with self.fake:
            self.assertEqual(self.command(), (0, f"{cues}: 1 analysed, 0 from the cache\n", ""))
        self.assertEqual(
            json.loads((cues / "l01.json").read_text(encoding="utf-8"))["cues"],
            [{"start": 0.0, "end": 0.5, "shape": "X"}],
        )
        with absent(self.directory / "empty"):
            self.assertEqual(self.command(), (0, f"{cues}: 0 analysed, 1 from the cache\n", ""))

    def test_project_character_and_rhubarb_problems_are_reported(self) -> None:
        (self.work / "takes" / "l01.wav").write_bytes(b"another take")
        with absent(self.directory / "empty"):
            self.assertEqual(
                self.command(),
                (1, "", f"{self.project}: cannot run rhubarb: No such file or directory\n"),
            )
        version = self.store / "max" / "v1"
        (version / "manifest.yml").unlink()
        self.assertEqual(
            self.command(),
            (1, "", f"{version / 'manifest.yml'}: cannot be read: No such file or directory\n"),
        )
        self.project.write_text(VALID.replace("fps: 30", "fps: 0"), encoding="utf-8")
        self.assertEqual(
            self.command(),
            (1, "", f"{self.project}: format.fps: Input should be greater than or equal to 1\n"),
        )

    def test_lipsync_needs_characters_work_and_a_project_and_rejects_abbreviations(self) -> None:
        for argv, missing in (
            (["lipsync"], "--characters, --work, project"),
            (["lipsync", "--char", "c", "--work", "w", "p.yml"], "--characters"),
        ):
            with self.subTest(argv=argv):
                code, _, stderr = run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn(f"the following arguments are required: {missing}", stderr)


class ComposeCommandTest(unittest.TestCase):
    studio: Studio

    def setUp(self) -> None:
        self.studio = Studio()
        self.addCleanup(self.studio.workspace.cleanup)
        self.studio.project(document())
        self.project = self.studio.source / "project.yml"

    def command(self, *options: str) -> tuple[object, str, str]:
        return run_main(
            [
                "compose",
                "--characters",
                str(self.studio.characters),
                "--work",
                str(self.studio.work),
                *options,
                str(self.project),
            ]
        )

    def test_environments_are_looked_for_where_the_command_says(self) -> None:
        value = document()
        value["scenes"][1]["environment"] = "moor@v3"
        self.studio.project(value)
        for options, store in (((), "environments"), (("--environments", "worlds"), "worlds")):
            with self.subTest(store=store):
                missing = f"{store}/moor/v3: is missing, so moor@v3 is not frozen\n"
                self.assertEqual(self.command(*options), (1, "", missing))

    def test_the_composition_is_written_with_its_length(self) -> None:
        directory = self.studio.work / "composition"
        self.assertEqual(self.command(), (0, f"{directory}: 80 frames at 10 fps\n", ""))
        self.assertTrue((directory / "assets" / "logo.png").is_file())

    def test_project_character_timeline_and_input_problems_are_reported(self) -> None:
        cues = self.studio.work / "cues" / "intro-1.json"
        cues.unlink()
        missing = f"line intro-1: no mouth cues at {cues}; run animonio lipsync first"
        self.assertEqual(self.command(), (1, "", f"{self.project}: {missing}\n"))
        version = self.studio.characters / "ada" / "v1"
        (version / "manifest.yml").unlink()
        self.assertEqual(
            self.command(),
            (1, "", f"{version / 'manifest.yml'}: cannot be read: No such file or directory\n"),
        )
        timeline = self.studio.work / "timeline.json"
        timeline.unlink()
        self.assertEqual(
            self.command(),
            (1, "", f"{self.project}: no timeline at {timeline}; run animonio timeline first\n"),
        )
        self.project.write_text(VALID.replace("fps: 30", "fps: 0"), encoding="utf-8")
        self.assertEqual(
            self.command(),
            (1, "", f"{self.project}: format.fps: Input should be greater than or equal to 1\n"),
        )

    def test_the_files_of_the_workspace_that_the_command_names_shape_the_scenes(self) -> None:
        freeze(write_dummy(self.studio.characters))
        value = document()
        value["characters"]["max"]["ref"] = "dummy@v1"
        shown = {"type": "character", "character": "max", "acts": [{"action": "shrug"}]}
        value["scenes"][0] |= {"elements": [shown], "situations": [{"holds": ["proud"]}]}
        self.studio.project(value)
        unknown = "scenes[0].situations[0].holds[0]: unknown situation 'proud'"
        self.assertIn(unknown, self.command()[2])
        self.assertEqual(self.command("--workspace", str(EXAMPLES))[::2], (0, ""))

    def test_clips_are_cut_by_the_installed_ffmpeg_and_ffprobe(self) -> None:
        value = document()
        value["assets"]["forest"] = "forest.mp4"
        value["scenes"][1]["background_video"] = {"asset": "forest"}
        (self.studio.source / "forest.mp4").write_bytes(b"video")
        self.studio.project(value)
        fake = FakeClips({"forest.mp4": "h264"})
        with (
            mock.patch.object(ffmpeg, "run", fake.ffmpeg),
            mock.patch.object(probe, "run", fake.ffprobe),
        ):
            self.assertEqual(self.command()[0], 0)
        folder = self.studio.work / "composition" / "assets" / "forest"
        self.assertEqual(len(list(folder.iterdir())), 20)

        def broken(_: list[str]) -> str:
            message = "ffmpeg exited with status 1: Conversion failed!"
            raise FFmpegError(message)

        with (
            mock.patch.object(ffmpeg, "run", broken),
            mock.patch.object(probe, "run", fake.ffprobe),
        ):
            failed = "asset forest: ffmpeg exited with status 1: Conversion failed!"
            self.assertEqual(self.command(), (1, "", f"{self.project}: {failed}\n"))

    def test_compose_needs_characters_work_and_a_project_and_rejects_abbreviations(self) -> None:
        for argv, missing in (
            (["compose"], "--characters, --work, project"),
            (["compose", "--char", "c", "--work", "w", "p.yml"], "--characters"),
        ):
            with self.subTest(argv=argv):
                code, _, stderr = run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn(f"the following arguments are required: {missing}", stderr)


class ActingCommandTest(unittest.TestCase):
    def setUp(self) -> None:
        self.studio = Studio()
        self.addCleanup(self.studio.workspace.cleanup)
        freeze(write_dummy(self.studio.characters))
        self.value = document()
        self.value["characters"]["max"]["ref"] = "dummy@v1"
        self.value["scenes"][0]["elements"] = [{"type": "character", "character": "max"}]
        self.value["scenes"][0]["sounds"] = [{"asset": "logo", "after": 3, "gain": 1}]
        self.studio.project(self.value)
        self.project = self.studio.source / "project.yml"

    def command(self, *options: str) -> tuple[object, str, str]:
        places = ("--characters", str(self.studio.characters), "--work", str(self.studio.work))
        return run_main(["acting", *places, *options, str(self.project)])

    def test_everything_a_character_does_on_its_own_is_listed_without_rendering(self) -> None:
        before = sorted(self.studio.work.rglob("*"))
        code, listed, problems = self.command()
        self.assertEqual((code, problems), (0, ""))
        self.assertEqual(sorted(self.studio.work.rglob("*")), before)
        self.assertRegex(
            listed, r"(?m)^intro, 3\.\d\d s: max plays startle for \d\.\d\d s because sound logo$"
        )
        self.assertRegex(listed, r"(?m)^intro, \d\.\d\d s: max [a-z -]+ for \d\.\d\d s$")
        run_main(
            [
                "compose",
                "--characters",
                str(self.studio.characters),
                "--work",
                str(self.studio.work),
                str(self.project),
            ]
        )
        told = json.loads((self.studio.work / "acting.json").read_text(encoding="utf-8"))
        self.assertEqual(
            [line.split(" for ")[0] for line in listed.splitlines()],
            [
                f"intro, {deed['at']:.2f} s: {deed['character']} {deed['does']}"
                for deed in told["intro"]
            ],
        )

    def test_a_situation_of_the_workspace_that_the_command_names_is_known(self) -> None:
        self.value["scenes"][0]["situations"] = [{"holds": ["proud"]}]
        self.studio.project(self.value)
        self.assertEqual(self.command()[0], 1)
        code, listed, problems = self.command("--workspace", str(EXAMPLES))
        self.assertEqual((code, problems), (0, ""))
        self.assertIn("max looks at the viewer", listed)

    def test_another_seed_is_tried_without_a_change_of_the_project(self) -> None:
        own, other = self.command()[1], self.command("--seed", "4")[1]
        self.assertEqual(self.command("--seed", "3")[1], own)
        self.assertNotEqual(own, other)
        self.studio.project(self.value | {"seed": 4})
        self.assertEqual(self.command()[1], other)
        code, _, refused = self.command("--seed", "x")
        self.assertEqual(code, 2)
        self.assertIn("argument --seed: 'x' is not a whole number of 0 or more", refused)

    def test_environments_are_looked_for_where_the_command_says(self) -> None:
        self.value["scenes"][1]["environment"] = "moor@v3"
        self.studio.project(self.value)
        for options, store in (((), "environments"), (("--environments", "worlds"), "worlds")):
            with self.subTest(store=store):
                missing = f"{store}/moor/v3: is missing, so moor@v3 is not frozen\n"
                self.assertEqual(self.command(*options), (1, "", missing))

    def test_problems_are_reported_with_the_project(self) -> None:
        self.value["scenes"][0]["situations"] = [{"after": 60, "holds": ["cold"]}]
        self.studio.project(self.value)
        late = "scene intro: situations[0].after: starts 54.00 s after the scene has ended"
        self.assertEqual(self.command(), (1, "", f"{self.project}: {late}\n"))
        self.value["scenes"][0]["situations"] = [{"holds": ["bored"]}]
        self.studio.project(self.value)
        code, listed, problems = self.command()
        self.assertEqual((code, listed), (1, ""))
        wrong = "scenes[0].situations[0].holds[0]: unknown situation 'bored'"
        self.assertTrue(problems.startswith(f"{self.project}: {wrong}"))
        timeline = self.studio.work / "timeline.json"
        timeline.unlink()
        missing = f"no timeline at {timeline}; run animonio timeline first"
        self.assertEqual(self.command(), (1, "", f"{self.project}: {missing}\n"))

    def test_help_describes_every_argument(self) -> None:
        listed = words(run_main(["--help"])[1])
        self.assertIn(
            "acting list what every 3D character does on its own, without rendering", listed
        )
        described = words(run_main(["acting", "--help"])[1])
        self.assertTrue(
            described.startswith(
                "usage: animonio acting [-h] [--seed N] --characters DIR --work DIR "
                "[--environments DIR] [--workspace DIR] project "
            )
        )
        self.assertIn(WORKSPACE_HELP, described)
        self.assertIn("project the project file", described)
        self.assertIn("--seed N the seed to try instead of that of the project", described)
        self.assertIn("--characters DIR the directory that holds the characters", described)
        self.assertIn("--work DIR the work directory that holds the timeline", described)
        self.assertIn(ENVIRONMENTS_HELP, described)

    def test_characters_work_and_a_project_are_needed_and_nothing_is_abbreviated(self) -> None:
        for argv, missing in (
            (["acting"], "--characters, --work, project"),
            (["acting", "--char", "c", "--work", "w", "p.yml"], "--characters"),
        ):
            with self.subTest(argv=argv):
                code, _, stderr = run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn(f"the following arguments are required: {missing}", stderr)


class VideoCommandTest(unittest.TestCase):
    studio: Studio
    fake: FakeHyperFrames

    def setUp(self) -> None:
        self.studio = Studio()
        self.addCleanup(self.studio.workspace.cleanup)
        self.studio.project(document())
        self.project = self.studio.source / "project.yml"
        composition = self.studio.work / "composition"
        composition.mkdir()
        (composition / "index.html").write_text("<html></html>", encoding="utf-8")
        self.fake = self.enterContext(FakeHyperFrames(self.studio.work.parent / "bin"))

    def command(self, workers: str) -> tuple[object, str, str]:
        return run_main(
            ["video", "--workers", workers, "--work", str(self.studio.work), str(self.project)]
        )

    def test_the_video_is_rendered_with_progress_by_the_configured_workers(self) -> None:
        stdout = progress("capture", 40, 80) + progress("capture", 80, 80)
        self.fake.plan(render=Answer(stdout, "", 0))
        video = self.studio.work / "video.mp4"
        reported = "".join(f"{self.project}: {done} of 80 frames rendered\n" for done in (40, 80))
        self.assertEqual(self.command("4"), (0, f"{video}: 80 frames at 10 fps\n", reported))
        render = self.fake.calls[1]
        self.assertEqual(render["cache"], str(self.studio.work / "cache" / "hyperframes"))
        self.assertEqual(render["arguments"][8:10], ["--workers", "4"])

    def test_project_timeline_and_renderer_problems_are_reported(self) -> None:
        self.fake.plan(render=Answer("", "Render failed: lint\n", 1))
        failed = "hyperframes exited with status 1: Render failed: lint"
        self.assertEqual(self.command("1"), (1, "", f"{self.project}: {failed}\n"))
        timeline = self.studio.work / "timeline.json"
        timeline.unlink()
        self.assertEqual(
            self.command("1"),
            (1, "", f"{self.project}: no timeline at {timeline}; run animonio timeline first\n"),
        )
        self.project.write_text(VALID.replace("fps: 30", "fps: 0"), encoding="utf-8")
        self.assertEqual(
            self.command("1"),
            (1, "", f"{self.project}: format.fps: Input should be greater than or equal to 1\n"),
        )

    def test_workers_must_be_a_whole_number_above_zero(self) -> None:
        for workers in ("0", "-2", "two", "1.5", ""):
            with self.subTest(workers=workers):
                code, stdout, stderr = self.command(workers)
                self.assertEqual((code, stdout), (2, ""))
                self.assertIn(
                    f"argument --workers: {workers!r} is not a whole number above 0", stderr
                )
        self.assertEqual(self.fake.calls, [])

    def test_video_needs_workers_work_and_a_project_and_rejects_abbreviations(self) -> None:
        for argv, missing in (
            (["video"], "--workers, --work, project"),
            (["video", "--work", "w", "--worker", "2", "p.yml"], "--workers"),
        ):
            with self.subTest(argv=argv):
                code, _, stderr = run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn(f"the following arguments are required: {missing}", stderr)


class MixCommandTest(unittest.TestCase):
    directory: Path
    work: Path
    project: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        self.work = self.directory / "build"
        (self.work / "takes").mkdir(parents=True)
        (self.work / "takes" / "l01.wav").write_bytes(b"RIFF")
        (self.directory / "bed.mp3").write_bytes(b"ID3")
        self.project = self.directory / "project.yml"
        self.write(VALID + "assets: {bed: bed.mp3}\nmusic: {asset: bed}\n", lines=True)

    def write(self, text: str, *, lines: bool) -> None:
        self.project.write_text(text, encoding="utf-8")
        spoken = [{"id": "l01", "start": 12, "end": 60}] if lines else []
        scene = {"id": "intro", "start": 0, "end": 90, "lines": spoken}
        timeline = {"fps": 30, "frames": 90, "scenes": [scene]}
        (self.work / "timeline.json").write_text(json.dumps(timeline), encoding="utf-8")

    def command(self, recorder: Recorder) -> tuple[object, str, str]:
        with mock.patch.object(ffmpeg, "run", recorder):
            return run_main(["mix", "--work", str(self.work), str(self.project)])

    def test_the_mix_is_reported_with_its_loudness_and_the_voice_over_the_music(self) -> None:
        recorder = Recorder([SPEECH, SPEECH, MUSIC, VOICE, FINAL, VOICE, UNDER, BETWEEN])
        reported = (
            f"{self.work / 'mix.wav'}: 90 frames at 30 fps, -16.0 LUFS, -1.5 dBTP; "
            "voice above the music: 17.5 dB while speaking, 14.0 dB between lines\n"
        )
        self.assertEqual(self.command(recorder), (0, reported, ""))
        self.assertEqual(recorder.calls[3][1], str(self.directory / "bed.mp3"))

    def test_an_unmeasurable_margin_and_a_voice_only_mix_say_so(self) -> None:
        recorder = Recorder([SPEECH, SPEECH, MUSIC, VOICE, FINAL, VOICE, SILENCE, BETWEEN])
        mixed = self.work / "mix.wav"
        _, stdout, _ = self.command(recorder)
        self.assertTrue(
            stdout.endswith(": not measurable while speaking, 14.0 dB between lines\n"), stdout
        )
        self.write(VALID, lines=True)
        self.assertEqual(
            self.command(Recorder([SPEECH, SPEECH, VOICE, FINAL])),
            (0, f"{mixed}: 90 frames at 30 fps, -16.0 LUFS, -1.5 dBTP\n", ""),
        )

    def test_a_silent_mix_is_reported_as_silent(self) -> None:
        spoken = '    lines:\n      - {id: l01, voice: narrator, text: "Hi."}\n'
        self.write(VALID.replace(spoken, "    min_duration: 3.0\n"), lines=False)
        self.assertEqual(
            self.command(Recorder([SILENCE, SILENCE])),
            (0, f"{self.work / 'mix.wav'}: 90 frames at 30 fps, silent\n", ""),
        )

    def test_project_timeline_and_mix_problems_are_reported(self) -> None:
        self.assertEqual(
            self.command(Recorder([], broken="-filter_complex")),
            (1, "", f"{self.project}: {BROKEN}\n"),
        )
        take = self.work / "takes" / "l01.wav"
        take.unlink()
        failed = f"line l01: no take at {take}; run animonio speak first"
        self.assertEqual(self.command(Recorder([])), (1, "", f"{self.project}: {failed}\n"))
        timeline = self.work / "timeline.json"
        timeline.unlink()
        self.assertEqual(
            self.command(Recorder([])),
            (1, "", f"{self.project}: no timeline at {timeline}; run animonio timeline first\n"),
        )
        self.project.write_text(VALID.replace("fps: 30", "fps: 0"), encoding="utf-8")
        self.assertEqual(
            self.command(Recorder([])),
            (1, "", f"{self.project}: format.fps: Input should be greater than or equal to 1\n"),
        )

    def test_mix_needs_work_and_a_project_and_rejects_abbreviations(self) -> None:
        for argv, missing in (
            (["mix"], "--work, project"),
            (["mix", "--wor", "w", "p.yml"], "--work"),
        ):
            with self.subTest(argv=argv):
                code, _, stderr = run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn(f"the following arguments are required: {missing}", stderr)


class RenderedTest(unittest.TestCase):
    directory: Path
    work: Path
    project: Path
    ffmpeg: FFmpeg

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        self.work = self.directory / "work"
        (self.work / "stems").mkdir(parents=True)
        (self.work / "composition").mkdir()
        (self.work / "timeline.json").write_text(json.dumps(TIMELINE), encoding="utf-8")
        (self.work / "stems" / "voice.wav").write_bytes(b"RIFF")
        (self.work / "composition" / "index.html").write_text("<html></html>", encoding="utf-8")
        self.project = self.directory / "project.yml"
        self.project.write_text(STUDIO, encoding="utf-8")
        self.video = self.directory / "out.mp4"
        self.video.write_bytes(b"mp4")
        self.ffmpeg = FakeFFmpeg(Loudness(-16.2, -1.6), silences((4.5, 8.0)))
        self.description = described(stream(), audio())
        self.capture = FakeCapture()
        self.caches: list[Path] = []

    def ffprobe(self, arguments: list[str]) -> str:
        if not self.description:
            raise ProbeError(arguments[-1])
        return self.description

    def snapshot(
        self, composition: Path, times: list[float], output: Path, cache: Path
    ) -> list[Path]:
        self.caches.append(cache)
        return self.capture(composition, times, output)

    def patched(self, argv: list[str]) -> tuple[object, str, str]:
        with (
            mock.patch.object(ffmpeg, "run", self.ffmpeg),
            mock.patch.object(probe, "run", self.ffprobe),
            mock.patch.object(cli, "snapshot", self.snapshot),
        ):
            return run_main(argv)


class VerifyCommandTest(RenderedTest):
    def command(self) -> tuple[object, str, str]:
        return self.patched(
            ["verify", "--work", str(self.work), str(self.video), str(self.project)]
        )

    def test_a_video_that_passes_is_reported_with_its_measurements_and_warnings(self) -> None:
        code, stdout, stderr = self.command()
        self.assertEqual(code, 0)
        reported = stdout.splitlines()
        self.assertEqual(
            reported[0], f"{self.video}: video h264 64x48 at 10/1 fps, 80 frames, 8.000 s"
        )
        self.assertEqual(len(reported), 6)
        self.assertEqual(reported[-1], f"{self.video}: verified")
        self.assertEqual(
            stderr,
            f"{self.video}: warning: no speech from 4.50 s to 6.00 s, 1.50 s, longer than 1.2 s\n",
        )
        self.assertEqual(self.caches, [self.work / "cache" / "hyperframes"] * 2)
        self.assertEqual(
            [composition for composition, _, _ in self.capture.calls],
            [self.work / "composition"] * 2,
        )

    def test_a_failed_check_is_reported_and_fails_the_run(self) -> None:
        self.description = described(stream(codec_name="hevc"), audio())
        code, stdout, stderr = self.command()
        self.assertEqual(code, 1)
        self.assertEqual(len(stdout.splitlines()), 5)
        self.assertNotIn("verified", stdout)
        self.assertTrue(stderr.endswith(f"{self.video}: failed: video codec hevc, expected h264\n"))

    def test_project_inputs_and_tool_problems_are_reported(self) -> None:
        def broken_snapshot(*_: object) -> list[Path]:
            message = "hyperframes exited with status 1: Page crashed"
            raise RenderError(message)

        def broken_ffmpeg(_: object) -> str:
            raise FFmpegError(BROKEN)

        with mock.patch.object(self, "snapshot", broken_snapshot):
            self.assertEqual(
                self.command(),
                (1, "", f"{self.project}: hyperframes exited with status 1: Page crashed\n"),
            )
        self.ffmpeg = broken_ffmpeg
        self.assertEqual(self.command(), (1, "", f"{self.project}: {BROKEN}\n"))
        self.description = ""
        self.assertEqual(self.command(), (1, "", f"{self.project}: {self.video}\n"))
        index = self.work / "composition" / "index.html"
        index.unlink()
        failed = f"no composition at {index}; run animonio compose first"
        self.assertEqual(self.command(), (1, "", f"{self.project}: {failed}\n"))
        timeline = self.work / "timeline.json"
        timeline.unlink()
        failed = f"no timeline at {timeline}; run animonio timeline first"
        self.assertEqual(self.command(), (1, "", f"{self.project}: {failed}\n"))
        self.project.write_text(STUDIO.replace("fps: 10", "fps: 0"), encoding="utf-8")
        self.assertEqual(
            self.command(),
            (1, "", f"{self.project}: format.fps: Input should be greater than or equal to 1\n"),
        )

    def test_verify_needs_work_a_video_and_a_project_and_rejects_abbreviations(self) -> None:
        for argv, missing in (
            (["verify"], "--work, video, project"),
            (["verify", "--wor", "w", "v.mp4", "p.yml"], "--work"),
        ):
            with self.subTest(argv=argv):
                code, _, stderr = run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn(f"the following arguments are required: {missing}", stderr)


class SheetCommandTest(RenderedTest):
    def command(self) -> tuple[object, str, str]:
        output = self.directory / "sheet.svg"
        argv = ["sheet", "--work", str(self.work), "--output", str(output)]
        return self.patched([*argv, str(self.video), str(self.project)])

    def test_the_sheet_is_written_with_a_card_per_line(self) -> None:
        output = self.directory / "sheet.svg"
        self.assertEqual(self.command(), (0, f"{output}: 2 lines\n", ""))
        drawn = output.read_text(encoding="utf-8")
        self.assertTrue(drawn.startswith('<svg xmlns="http://www.w3.org/2000/svg"'))
        self.assertIn(">Max shows you around.</text>", drawn)

    def test_project_timeline_and_tool_problems_are_reported(self) -> None:
        def broken_ffmpeg(_: object) -> str:
            raise FFmpegError(BROKEN)

        self.ffmpeg = broken_ffmpeg
        self.assertEqual(self.command(), (1, "", f"{self.project}: {BROKEN}\n"))
        scene = {"id": "title", "start": 0, "end": 20, "lines": []}
        title = {"fps": 10, "frames": 20, "scenes": [scene]}
        (self.work / "timeline.json").write_text(json.dumps(title), encoding="utf-8")
        self.project.write_text(
            "format: {width: 64, height: 48, fps: 10}\n"
            "scenes:\n  - {id: title, min_duration: 2.0}\n",
            encoding="utf-8",
        )
        failed = "the project has no lines to put on a contact sheet"
        self.assertEqual(self.command(), (1, "", f"{self.project}: {failed}\n"))
        timeline = self.work / "timeline.json"
        timeline.unlink()
        failed = f"no timeline at {timeline}; run animonio timeline first"
        self.assertEqual(self.command(), (1, "", f"{self.project}: {failed}\n"))
        self.project.write_text(STUDIO.replace("fps: 10", "fps: 0"), encoding="utf-8")
        self.assertEqual(
            self.command(),
            (1, "", f"{self.project}: format.fps: Input should be greater than or equal to 1\n"),
        )
        self.assertFalse((self.directory / "sheet.svg").exists())

    def test_sheet_needs_work_an_output_a_video_and_a_project(self) -> None:
        code, _, stderr = run_main(["sheet"])
        self.assertEqual(code, 2)
        self.assertIn(
            "the following arguments are required: --work, --output, video, project", stderr
        )


class RenderCommandTest(unittest.TestCase):
    directory: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        self.work = self.directory / "work"
        self.output = self.directory / "out" / "intro.mp4"
        self.project = self.directory / "project.yml"
        self.calls: list[tuple[Request, PipelineTools, Console, object, object]] = []
        self.snapshots: list[tuple[Path, list[float], Path, Path]] = []
        self.succeeds = True

    def render_project(
        self,
        request: Request,
        tools: PipelineTools,
        console: Console,
        clock: object,
        stages: object,
    ) -> bool:
        self.calls.append((request, tools, console, clock, stages))
        console.say("said")
        console.warn("warned")
        console.progress(1, 2)
        tools.capture(self.work / "composition", [0.5], self.work / "verify")
        return self.succeeds

    def snapshot(
        self, composition: Path, times: list[float], output: Path, cache: Path
    ) -> list[Path]:
        self.snapshots.append((composition, times, output, cache))
        return []

    def command(self, *extra: str) -> tuple[object, str, str]:
        argv = [
            "render",
            *("--engines", str(self.directory / "engines.yml")),
            *("--characters", str(self.directory / "characters")),
            *("--work", str(self.work), "--workers", "3", "--output", str(self.output)),
            *extra,
            str(self.project),
        ]
        with (
            mock.patch.object(cli, "render_project", self.render_project),
            mock.patch.object(cli, "snapshot", self.snapshot),
        ):
            return run_main(argv)

    def test_the_render_runs_the_pipeline_with_the_real_tools_and_prints_as_it_goes(self) -> None:
        reported = f"warned\n{self.project}: 1 of 2 frames rendered\n"
        self.assertEqual(self.command(), (0, "said\n", reported))
        ((request, tools, _, clock, stages),) = self.calls
        library = request.stores.library
        self.assertIsNone(library.workspace)
        self.assertEqual(
            request,
            Request(
                self.project,
                self.directory / "engines.yml",
                Stores(self.directory / "characters", Path("environments"), library),
                self.work,
                self.output,
                None,
            ),
        )
        cache = self.work / "cache" / "hyperframes"
        self.assertEqual(
            (tools.ffmpeg, tools.ffprobe, tools.ffmpeg_version, tools.renderer),
            (ffmpeg.run, probe.run, ffmpeg.version, HyperFrames(3, cache)),
        )
        self.assertEqual(
            self.snapshots, [(self.work / "composition", [0.5], self.work / "verify", cache)]
        )
        self.assertEqual((clock, stages), (time.monotonic, STAGES))

    def test_the_environments_may_be_somewhere_else_and_a_workspace_may_be_named(self) -> None:
        self.command("--environments", "worlds", "--workspace", str(EXAMPLES))
        stores = self.calls[0][0].stores
        self.assertEqual(
            (stores.characters, stores.environments, stores.library.workspace),
            (self.directory / "characters", Path("worlds"), EXAMPLES),
        )

    def test_a_failed_render_exits_with_one(self) -> None:
        self.succeeds = False
        self.assertEqual(self.command("--from", "lip-sync")[0], 1)
        self.assertEqual(self.calls[0][0].start, "lip-sync")

    def test_the_output_must_be_an_mp4_and_from_must_name_a_stage(self) -> None:
        self.output = self.directory / "intro.mov"
        code, stdout, stderr = self.command()
        self.assertEqual((code, stdout), (2, ""))
        self.assertIn(f"argument --output: '{self.output}' does not end in .mp4", stderr)
        self.output = self.directory / "intro.mp4"
        code, _, stderr = self.command("--from", "lipsync")
        self.assertEqual(code, 2)
        self.assertIn("argument --from: invalid choice: 'lipsync'", stderr)
        self.assertEqual(self.calls, [])

    def test_render_needs_every_path_and_rejects_abbreviations(self) -> None:
        for argv, missing in (
            (["render"], "--engines, --characters, --work, --workers, --output, project"),
            (
                [
                    "render",
                    *("--engines", "e.yml", "--characters", "c", "--work", "w", "--workers", "2"),
                    *("--out", "o.mp4", "p.yml"),
                ],
                "--output",
            ),
        ):
            with self.subTest(argv=argv):
                code, _, stderr = run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn(f"the following arguments are required: {missing}", stderr)


class CharacterCommandTest(unittest.TestCase):
    store: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.store = Path(workspace.name)
        write_character(self.store, "max", definition(), EVERY_LAYER)

    def command(self, action: str, *arguments: str) -> tuple[object, str, str]:
        return run_main(["character", action, "--characters", str(self.store), *arguments])

    def test_validate_reports_a_valid_character(self) -> None:
        self.assertEqual(self.command("validate", "max"), (0, f"{self.store / 'max'}: valid\n", ""))

    def test_an_invalid_character_prints_every_problem_and_returns_one(self) -> None:
        (self.store / "max" / "layers" / "head.svg").unlink()
        (self.store / "max" / "layers" / "body.svg").unlink()
        layers = self.store / "max" / "layers"
        for action, arguments in (
            ("validate", ["max"]),
            ("sheet", ["max", "--output", str(self.store / "sheet.svg")]),
            ("freeze", ["max"]),
        ):
            with self.subTest(action=action):
                self.assertEqual(
                    self.command(action, *arguments),
                    (
                        1,
                        "",
                        f"{layers / 'body.svg'}: is missing\n{layers / 'head.svg'}: is missing\n",
                    ),
                )
        self.assertEqual(sorted(path.name for path in self.store.iterdir()), ["max"])
        self.assertEqual(
            sorted(path.name for path in (self.store / "max").iterdir()),
            ["character.yml", "layers"],
        )

    def test_sheet_writes_the_contact_sheet_to_the_output(self) -> None:
        output = self.store / "sheet.svg"
        self.assertEqual(self.command("sheet", "max", "--output", str(output)), (0, "", ""))
        self.assertEqual(output.read_text(encoding="utf-8"), sheet.render(load(self.store, "max")))

    def test_sheet_of_a_3d_character_is_drawn_by_hyperframes(self) -> None:
        directory = write_figure(self.store, "doll")
        output = self.store / "doll.svg"
        capture = FakeCapture()
        caches: list[Path] = []

        def snapshot(composition: Path, times: list[float], shots: Path, cache: Path) -> list[Path]:
            caches.append(cache)
            return capture(composition, times, shots)

        with mock.patch.object(cli, "snapshot", snapshot):
            drawn = self.command("sheet", "doll", "--output", str(output))
        self.assertEqual(drawn, (0, "", ""))
        self.assertEqual(
            output.read_text(encoding="utf-8"),
            figure_sheet.render(load_figure(directory, "doll"), FakeCapture()),
        )
        composition, _, _ = capture.calls[0]
        self.assertEqual(caches, [composition.parent / "cache" / "hyperframes"])

    def test_a_failure_of_hyperframes_names_the_3d_character(self) -> None:
        directory = write_figure(self.store, "doll")
        output = self.store / "doll.svg"
        failed = "hyperframes exited with status 1: Page crashed"
        with mock.patch.object(cli, "snapshot", side_effect=RenderError(failed)):
            drawn = self.command("sheet", "doll", "--output", str(output))
        self.assertEqual(drawn, (1, "", f"{directory}: {failed}\n"))
        self.assertFalse(output.exists())

    def test_validate_and_freeze_take_a_3d_character(self) -> None:
        directory = write_figure(self.store, "doll")
        self.assertEqual(self.command("validate", "doll"), (0, f"{directory}: valid\n", ""))
        frozen = f"{directory / 'v1'}: frozen as doll@v1\n"
        self.assertEqual(self.command("freeze", "doll"), (0, frozen, ""))
        self.assertEqual(verify(self.store, "doll@v1"), [])

    def test_freeze_stores_the_next_version_and_names_its_reference(self) -> None:
        version = self.store / "max" / "v1"
        self.assertEqual(self.command("freeze", "max"), (0, f"{version}: frozen as max@v1\n", ""))
        self.assertEqual(verify(self.store, "max@v1"), [])
        self.assertEqual(
            self.command("freeze", "max")[1], f"{version.with_name('v2')}: frozen as max@v2\n"
        )

    def test_every_action_needs_the_characters_directory_and_an_id(self) -> None:
        for argv in (
            ["character"],
            ["character", "validate", "max"],
            ["character", "freeze", "--characters", "x"],
        ):
            with self.subTest(argv=argv):
                code, _, stderr = run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn("the following arguments are required:", stderr)

    def test_action_options_cannot_be_abbreviated(self) -> None:
        for action in ("validate", "sheet", "freeze"):
            with self.subTest(action=action):
                code, _, stderr = run_main(["character", action, "--char", str(self.store), "max"])
                self.assertEqual(code, 2)
                self.assertIn("the following arguments are required: --characters", stderr)


class ActionCommandTest(unittest.TestCase):
    store: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.store = Path(workspace.name)
        self.output = self.store / "sheet.svg"

    def sheet(self, name: str, characters: Path, character: str) -> tuple[object, str, str]:
        options = ("--characters", str(characters), "--character", character)
        return run_main(["action", "sheet", *options, "--output", str(self.output), name])

    def test_validate_reports_a_valid_action(self) -> None:
        self.assertEqual(run_main(["action", "validate", "walk"]), (0, "walk: valid\n", ""))

    def test_an_invalid_action_prints_every_problem_and_returns_one(self) -> None:
        path = self.store / "nod.yml"
        path.write_text(
            "{loop: false, seconds: 1, contacts: [], "
            "poses: [{at: 0, turns: {wing: {x: 5}, head: {x: 30}}}]}",
            encoding="utf-8",
        )
        problems = (
            f"{path}: poses[0].turns.wing: unknown bone\n"
            f"{path}: poses[0].turns.head.x: 30 is beyond the limits -25 to 25\n"
        )
        self.assertEqual(run_main(["action", "validate", str(path)]), (1, "", problems))
        self.assertEqual(self.sheet(str(path), CHARACTERS, "dummy"), (1, "", problems))

    def test_sheet_draws_the_character_in_the_action_by_hyperframes(self) -> None:
        capture = FakeCapture()
        caches: list[Path] = []

        def snapshot(composition: Path, times: list[float], shots: Path, cache: Path) -> list[Path]:
            caches.append(cache)
            return capture(composition, times, shots)

        path = self.store / "stroll.yml"
        path.write_bytes((LIBRARY / "two_legged" / "walk.yml").read_bytes())
        with mock.patch.object(cli, "snapshot", snapshot):
            drawn = self.sheet(str(path), CHARACTERS, "dummy")
        self.assertEqual(drawn, (0, "", ""))
        figure = load_figure(CHARACTERS / "dummy", "dummy")
        self.assertEqual(
            self.output.read_text(encoding="utf-8"),
            action_sheet.render(
                figure, "stroll", load_action("walk", TWO_LEGGED, SHELF), FakeCapture()
            ),
        )
        composition, _, _ = capture.calls[0]
        self.assertEqual(caches, [composition.parent / "cache" / "hyperframes"])

    def test_an_action_of_the_workspace_is_named_like_one_of_the_library(self) -> None:
        self.assertEqual(run_main(["action", "validate", "shrug"])[0], 1)
        named = ("--workspace", str(EXAMPLES), "shrug")
        self.assertEqual(run_main(["action", "validate", *named]), (0, "shrug: valid\n", ""))
        options = ("--characters", str(CHARACTERS), "--character", "dummy")
        capture = FakeCapture()

        def snapshot(composition: Path, times: list[float], shots: Path, _: Path) -> list[Path]:
            return capture(composition, times, shots)

        with mock.patch.object(cli, "snapshot", snapshot):
            drawn = run_main(["action", "sheet", *options, "--output", str(self.output), *named])
        self.assertEqual(drawn, (0, "", ""))
        self.assertIn("shrug", self.output.read_text(encoding="utf-8"))

    def test_only_a_3d_character_plays_actions(self) -> None:
        write_character(self.store, "max", definition(), EVERY_LAYER)
        problem = f"{self.store / 'max'}: only a 3D character plays actions\n"
        self.assertEqual(self.sheet("walk", self.store, "max"), (1, "", problem))
        missing = self.store / "leo" / "character.yml"
        self.assertEqual(
            self.sheet("walk", self.store, "leo"),
            (1, "", f"{missing}: cannot be read: No such file or directory\n"),
        )
        self.assertFalse(self.output.exists())

    def test_a_failure_of_hyperframes_names_the_character(self) -> None:
        failed = "hyperframes exited with status 1: Page crashed"
        with mock.patch.object(cli, "snapshot", side_effect=RenderError(failed)):
            drawn = self.sheet("wave", CHARACTERS, "dummy")
        self.assertEqual(drawn, (1, "", f"{CHARACTERS / 'dummy'}: {failed}\n"))
        self.assertFalse(self.output.exists())

    def test_every_option_is_required_and_written_out(self) -> None:
        for argv, missing in (
            (["action"], "ACTION"),
            (["action", "validate"], "NAME"),
            (["action", "sheet"], "--characters, --character, --output, NAME"),
            (["action", "sheet", "--char", "x", "walk"], "--characters, --character, --output"),
        ):
            with self.subTest(argv=argv):
                code, _, stderr = run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn(f"the following arguments are required: {missing}\n", stderr)


class SituationCommandTest(unittest.TestCase):
    def test_validate_checks_a_situation_of_the_library_and_of_the_workspace(self) -> None:
        self.assertEqual(run_main(["situation", "validate", "cold"]), (0, "cold: valid\n", ""))
        code, _, stderr = run_main(["situation", "validate", "proud"])
        known = "calm, cold, dark, joyful, steep, tired, unwell"
        self.assertEqual((code, stderr), (1, f"proud: is no situation, expected one of: {known}\n"))
        self.assertEqual(
            run_main(["situation", "validate", "--workspace", str(EXAMPLES), "proud"]),
            (0, "proud: valid\n", ""),
        )

    def test_an_action_and_a_name_are_required_and_written_out(self) -> None:
        for argv, missing in ((["situation"], "ACTION"), (["situation", "validate"], "NAME")):
            with self.subTest(argv=argv):
                code, _, stderr = run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn(f"the following arguments are required: {missing}\n", stderr)
        code, _, stderr = run_main(["situation", "validate", "--work", "x", "cold"])
        self.assertEqual(code, 2)
        self.assertIn("unrecognized arguments: --work", stderr)


class EnvironmentCommandTest(unittest.TestCase):
    store: Path
    clips: FakeClips

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.store = Path(workspace.name)
        self.clips = FakeClips({"brook.mp4": "h264", "mill-%d.png": "png"})

    def command(self, action: str, environment_id: str) -> tuple[object, str, str]:
        with mock.patch.object(probe, "run", self.clips.ffprobe):
            return run_main(
                ["environment", action, "--environments", str(self.store), environment_id]
            )

    def test_a_valid_environment_is_reported_and_frozen(self) -> None:
        directory = write_world(self.store, "meadow")
        self.assertEqual(self.command("validate", "meadow"), (0, f"{directory}: valid\n", ""))
        self.assertFalse((directory / "v1").exists())
        self.assertEqual(
            self.command("freeze", "meadow"),
            (0, f"{directory / 'v1'}: frozen as meadow@v1\n", ""),
        )
        self.assertEqual(frozen.verify(self.store, "meadow@v1"), [])

    def test_every_problem_is_printed_and_nothing_is_frozen(self) -> None:
        directory = write_world(self.store, "meadow")
        self.clips.codecs["brook.mp4"] = None
        problem = f"{directory / 'clips' / 'brook.mp4'}: holds no video\n"
        for action in ("validate", "freeze"):
            with self.subTest(action=action):
                self.assertEqual(self.command(action, "meadow"), (1, "", problem))
        (directory / "pictures" / "sky.yml").unlink()
        (directory / "models" / "build.py").unlink()
        self.assertEqual(
            self.command("freeze", "meadow"),
            (
                1,
                "",
                (
                    f"{directory / 'models' / 'build.py'}: is missing\n"
                    f"{directory / 'pictures' / 'sky.yml'}: is missing: it says what made the "
                    "picture or clip next to it\n"
                ),
            ),
        )
        self.assertFalse((directory / "v1").exists())

    def test_help_describes_the_actions(self) -> None:
        _, described, _ = run_main(["environment", "--help"])
        listed = words(described)
        self.assertIn(
            "validate check an environment, its files, and the records of what made them", listed
        )
        self.assertIn("freeze store the next immutable environment version", listed)
        _, described, _ = run_main(["environment", "freeze", "--help"])
        listed = words(described)
        self.assertIn(ENVIRONMENTS_HELP, listed)
        self.assertIn("ID the environment id", listed)

    def test_an_action_and_an_id_are_required_and_written_out(self) -> None:
        for argv, missing in (
            (["environment"], "ACTION"),
            (["environment", "validate"], "ID"),
        ):
            with self.subTest(argv=argv):
                code, _, stderr = run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn(f"the following arguments are required: {missing}\n", stderr)
        code, _, stderr = run_main(["environment", "freeze", "--env", "x"])
        self.assertEqual(code, 2)
        self.assertIn("unrecognized arguments: --env\n", stderr)


class WorkspaceCommandTest(unittest.TestCase):
    space: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.space = Path(workspace.name) / "mine"

    def test_a_new_workspace_is_created_from_the_named_checkout_and_is_whole(self) -> None:
        created = run_main(["workspace", "new", "--source", str(ROOT), str(self.space)])
        self.assertEqual(created, (0, f"{self.space}: created with 6 example projects\n", ""))
        self.assertEqual(
            run_main(["workspace", "check", str(self.space)]),
            (0, f"{self.space}: 3 frozen versions, 3 own files, and 6 projects are whole\n", ""),
        )

    def test_the_current_folder_is_the_checkout_when_no_other_is_named(self) -> None:
        with contextlib.chdir(ROOT):
            code, _, _ = run_main(["workspace", "new", str(self.space)])
        self.assertEqual(code, 0)
        self.assertTrue((self.space / "workspace.yml").is_file())

    def test_a_problem_is_printed_with_its_file(self) -> None:
        self.assertEqual(
            run_main(["workspace", "check", str(self.space)]),
            (1, "", f"{self.space}/workspace.yml: cannot be read: No such file or directory\n"),
        )
        self.space.mkdir()
        (self.space / "photo.jpg").write_bytes(b"mine")
        self.assertEqual(
            run_main(["workspace", "new", "--source", str(ROOT), str(self.space)]),
            (
                1,
                "",
                f"{self.space}: holds something already: name a new or an empty folder\n",
            ),
        )

    def test_help_describes_the_actions(self) -> None:
        _, described, _ = run_main(["--help"])
        self.assertIn(
            "workspace create and check the folder that holds everything you make",
            words(described),
        )
        _, described, _ = run_main(["workspace", "--help"])
        listed = words(described)
        self.assertIn(
            "new create a workspace with the public dummies, the forest, and the examples", listed
        )
        self.assertIn(
            "check check every frozen version against its manifest, every action, small movement, "
            "and situation, and every project",
            listed,
        )
        _, described, _ = run_main(["workspace", "new", "--help"])
        listed = words(described)
        self.assertIn("DIR the workspace", listed)
        self.assertIn(
            "--source DIR the folder of Animonio to copy from (the current folder when left out)",
            listed,
        )

    def test_an_action_and_a_folder_are_required_and_written_out(self) -> None:
        for argv, missing in ((["workspace"], "ACTION"), (["workspace", "check"], "DIR")):
            with self.subTest(argv=argv):
                code, _, stderr = run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn(f"the following arguments are required: {missing}\n", stderr)
        code, _, stderr = run_main(["workspace", "new", "--sou", "x", "y"])
        self.assertEqual(code, 2)
        self.assertIn("unrecognized arguments: --sou", stderr)


class RecipeCommandTest(unittest.TestCase):
    root: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.store, self.parts = self.root / "characters", self.root / "parts"
        write_style(self.parts, "flat")

    def command(self, action: str, *arguments: str) -> tuple[object, str, str]:
        paths = ["--characters", str(self.store), "--parts", str(self.parts)]
        return run_main(["character", action, *paths, *arguments])

    def test_build_assembles_a_valid_character_from_its_recipe(self) -> None:
        write_document(self.store, "max", recipe())
        directory = self.store / "max"
        self.assertEqual(
            self.command("build", "max"), (0, f"{directory}: built from recipe.yml\n", "")
        )
        validated = run_main(["character", "validate", "--characters", str(self.store), "max"])
        self.assertEqual(validated, (0, f"{directory}: valid\n", ""))

    def test_random_writes_a_recipe_that_builds(self) -> None:
        path = self.store / "red-fox" / "recipe.yml"
        self.assertEqual(
            self.command("random", "--seed", "7", "--voice", "speech/kokoro/af_heart", "red-fox"),
            (0, f"{path}: drawn with seed 7\n", ""),
        )
        drawn = yaml.safe_load(path.read_text(encoding="utf-8"))
        voice = Voice(engine="speech", model="kokoro", voice="af_heart")
        self.assertEqual(
            drawn, random_recipe(self.parts, "red-fox", 7, voice).model_dump(exclude_none=True)
        )
        self.assertEqual(self.command("build", "red-fox")[0], 0)

    def test_recipe_and_library_problems_are_printed_with_their_files(self) -> None:
        path = write_document(self.store, "max", recipe(face="oval"))
        self.assertEqual(
            self.command("build", "max"),
            (1, "", f"{path}: face: unknown face shape 'oval', expected one of: round, square\n"),
        )
        empty = self.root / "empty"
        code, stdout, stderr = run_main(
            [
                *("character", "random", "--characters", str(self.store), "--parts", str(empty)),
                *("--seed", "1", "--voice", "speech/kokoro/af_heart", "max"),
            ]
        )
        self.assertEqual(
            (code, stdout, stderr), (1, "", f"{empty}: holds no style with a style.yml\n")
        )

    def test_the_seed_and_voice_must_be_well_formed(self) -> None:
        shape = "is not a voice as engine/model/voice, such as speech/kokoro/af_heart"
        for option, value, message in (
            ("--seed", "-1", "argument --seed: '-1' is not a whole number of 0 or more"),
            ("--seed", "one", "argument --seed: 'one' is not a whole number of 0 or more"),
            ("--voice", "kokoro/af_heart", f"argument --voice: 'kokoro/af_heart' {shape}"),
            (
                "--voice",
                "Speech/kokoro/af_heart",
                f"argument --voice: 'Speech/kokoro/af_heart' {shape}",
            ),
        ):
            arguments = {"--seed": "1", "--voice": "speech/kokoro/af_heart", option: value}
            with self.subTest(option=option, value=value):
                code, stdout, stderr = self.command(
                    "random", *(item for pair in arguments.items() for item in pair), "max"
                )
                self.assertEqual((code, stdout), (2, ""))
                self.assertIn(message, stderr)

    def test_build_and_random_need_the_characters_the_parts_and_an_id(self) -> None:
        for argv, missing in (
            (["character", "build"], "--characters, --parts, ID"),
            (
                ["character", "random", "--characters", "c", "--parts", "p", "max"],
                "--seed, --voice",
            ),
            (["character", "build", "--characters", "c", "--part", "p", "max"], "--parts"),
        ):
            with self.subTest(argv=argv):
                code, _, stderr = run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn(f"the following arguments are required: {missing}", stderr)


class StudioCommandTest(unittest.TestCase):
    root: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.store = self.root / "characters"
        (self.store / "max").mkdir(parents=True)
        (self.store / "max" / "generation.yml").write_text(
            yaml.safe_dump(brief()), encoding="utf-8"
        )
        self.engines = self.root / "engines.yml"
        self.write_engines(generation={"url": "http://comfyui:8188", "timeout": 60})
        self.painter = Painter(shift=(2, 1))
        self.engines_seen: list[Generation] = []

    def write_engines(self, **sections: Any) -> None:
        speech = {"speech": {"url": "http://speech:8000", "timeout": 5, "models": {"k": KOKORO}}}
        self.engines.write_text(yaml.safe_dump({"engines": speech, **sections}), encoding="utf-8")

    def runner(
        self, engine: Generation, progress: Callable[[Workflow, Progress], None]
    ) -> Callable[[Workflow, Sequence[tuple[str, str]], int], bytes]:
        self.engines_seen.append(engine)

        def run(workflow: Workflow, inputs: Sequence[tuple[str, str]], seed: int) -> bytes:
            progress(workflow, Started("9", "SamplerCustomAdvanced"))
            return self.painter(workflow, inputs, seed)

        return run

    def command(
        self, action: str, *arguments: str, workflows: Path = WORKFLOWS
    ) -> tuple[object, str, str]:
        tools = ["--engines", str(self.engines), "--workflows", str(workflows)]
        argv = ["character", action, "--characters", str(self.store)]
        if action != "pick":
            argv += tools
        with mock.patch.object(cli, "comfyui_runner", self.runner):
            return run_main([*argv, *arguments])

    def test_a_character_is_generated_picked_and_made_from_the_command_line(self) -> None:
        directory = self.store / "max"
        code, stdout, stderr = self.command("generate", "--seed", "7", "max")
        self.assertEqual(
            (code, stdout),
            (
                0,
                (
                    f"{directory}/candidates/1.png: candidate 1 with seed 7\n"
                    f"{directory}/candidates/2.png: candidate 2 with seed 8\n"
                ),
            ),
        )
        started = f"{WORKFLOWS / 'text-to-image.yml'}: node 9 (SamplerCustomAdvanced): started\n"
        self.assertEqual(stderr, started * 2)
        self.assertEqual(self.engines_seen, [Generation(url="http://comfyui:8188", timeout=60)])
        self.assertEqual(
            self.command("pick", "max", "2"),
            (0, f"{directory}: candidate 2 with seed 8 is the base\n", ""),
        )
        code, stdout, _ = self.command("variants", "--seed", "11", "max")
        self.assertEqual((code, stdout), (0, f"{directory}: 10 layers made\n"))
        code, stdout, stderr = self.command(
            "variants", "--seed", "12", "--only", "mouth/d", "--only", "eyes-closed", "max"
        )
        self.assertEqual((code, stdout), (0, f"{directory}: 10 layers made\n"))
        self.assertEqual(
            stderr.splitlines(),
            [
                f"{WORKFLOWS / name}.yml: node 9 (SamplerCustomAdvanced): started"
                for name in ("edit-in-place", "remove-background") * 2
            ],
        )
        self.assertEqual(
            run_main(["character", "validate", "--characters", str(self.store), "max"]),
            (0, f"{directory}: valid\n", ""),
        )

    def layers(self) -> dict[str, bytes]:
        root = self.store / "max" / "layers"
        return {
            path.relative_to(root).as_posix(): path.read_bytes() for path in root.rglob("*.png")
        }

    def test_a_reviewed_character_keeps_its_layers_when_one_is_made_again_and_freezes(
        self,
    ) -> None:
        directory = self.store / "max"
        self.command("generate", "--seed", "7", "max")
        self.assertTrue((directory / "candidates" / "sheet.svg").is_file())
        self.command("pick", "max", "2")
        self.command("variants", "--seed", "11", "max")
        before = self.layers()
        self.painter.shift = (-3, 2)
        self.assertEqual(self.command("variants", "--seed", "12", "--only", "mouth/d", "max")[0], 0)
        after = self.layers()
        self.assertEqual(sorted(after), sorted(before))
        self.assertEqual(
            {name: data for name, data in after.items() if name != "mouth/d.png"},
            {name: data for name, data in before.items() if name != "mouth/d.png"},
        )
        sheet = self.root / "max.svg"
        argv = ["--characters", str(self.store)]
        self.assertEqual(
            run_main(["character", "sheet", *argv, "--output", str(sheet), "max"]),
            (0, "", ""),
        )
        self.assertIn("mouth D", sheet.read_text(encoding="utf-8"))
        self.assertEqual(
            run_main(["character", "freeze", *argv, "max"]),
            (0, f"{directory / 'v1'}: frozen as max@v1\n", ""),
        )
        manifest = yaml.safe_load((directory / "v1" / "manifest.yml").read_text())
        provenance = manifest["provenance"]
        self.assertEqual(
            {name: made["seed"] for name, made in provenance["layers"].items()},
            {
                "body": 8,
                "eyes-closed": 11,
                "eyes-open": 8,
                **{f"mouth/{shape}": 11 for shape in "abcef"},
                "mouth/d": 12,
            },
        )
        self.assertEqual(provenance["layers"]["body"]["workflow"], "text-to-image")
        self.assertIn("wide open", provenance["layers"]["mouth/d"]["prompt"])
        self.assertEqual(provenance["seeds"], [8, 11, 12])
        self.assertEqual(
            sorted(provenance["workflows"]), ["edit-in-place", "remove-background", "text-to-image"]
        )
        self.assertEqual(len(provenance["models"]), 4)
        self.assertEqual(sorted(manifest["files"])[:2], ["character.yml", "layers/body.png"])

    def test_problems_are_printed_with_their_files(self) -> None:
        directory = self.store / "max"
        self.assertEqual(
            self.command("pick", "max", "1"),
            (1, "", f"{directory / 'draft.yml'}: is missing; run animonio character generate\n"),
        )
        self.assertEqual(
            self.command("variants", "--seed", "1", "max"),
            (1, "", f"{directory / 'draft.yml'}: is missing; run animonio character generate\n"),
        )
        missing = self.root / "none"
        self.assertEqual(
            self.command("generate", "--seed", "1", "max", workflows=missing),
            (
                1,
                "",
                f"{missing / 'text-to-image.yml'}: cannot be read: No such file or directory\n",
            ),
        )
        self.write_engines()
        self.assertEqual(
            self.command("generate", "--seed", "1", "max"),
            (1, "", f"{self.engines}: generation: is required to run a workflow\n"),
        )

    def test_failed_jobs_and_values_that_do_not_fit_the_workflow_name_the_character(
        self,
    ) -> None:
        failure = "node 9 (SamplerCustomAdvanced) failed: OutOfMemoryError: CUDA"
        self.painter = mock.Mock(side_effect=GenerationError(failure))
        directory = self.store / "max"
        self.assertEqual(
            self.command("generate", "--seed", "1", "max"),
            (
                1,
                "",
                (
                    f"{WORKFLOWS / 'text-to-image.yml'}: node 9 (SamplerCustomAdvanced): started\n"
                    f"{directory}: {failure}\n"
                ),
            ),
        )
        workflows = self.root / "workflows"
        shutil.copytree(WORKFLOWS, workflows)
        declaration = workflows / "text-to-image.yml"
        document = yaml.safe_load(declaration.read_text(encoding="utf-8"))
        document["inputs"]["negative"] = {
            "description": "Sampler.",
            "type": "text",
            "targets": [{"node": "8", "input": "sampler_name"}],
        }
        declaration.write_text(yaml.safe_dump(document), encoding="utf-8")
        argv = ["character", "generate", "--characters", str(self.store), "--seed", "1"]
        tools = ["--engines", str(self.engines), "--workflows", str(workflows)]
        self.assertEqual(
            run_main([*argv, *tools, "max"]),
            (1, "", f"{directory}: input negative: is required\n"),
        )

    def test_a_candidate_is_a_whole_number_above_0(self) -> None:
        code, _, stderr = self.command("pick", "max", "0")
        self.assertEqual(code, 2)
        self.assertIn("argument CANDIDATE: '0' is not a whole number above 0", stderr)


class RigCommandTest(unittest.TestCase):
    root: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.store = self.root / "characters"
        self.directory = write_brief(self.store, "mia")
        layered(self.directory / "mia.psd", (64, 96), RIG_PARTS)
        self.engines = self.root / "engines.yml"
        self.rigger = FakeRigger()

    def write_engines(self, **sections: Any) -> None:
        speech = {"speech": {"url": "http://speech:8000", "timeout": 5, "models": {"k": KOKORO}}}
        self.engines.write_text(yaml.safe_dump({"engines": speech, **sections}), encoding="utf-8")

    def rig(self) -> tuple[object, str, str]:
        argv = ["character", "rig", "--characters", str(self.store), "--engines", str(self.engines)]
        with mock.patch.object(cli, "IMAGE2LIVE2D", self.rigger.tools()):
            return run_main([*argv, "mia"])

    def test_rig_help_describes_its_arguments(self) -> None:
        _, actions, _ = run_main(["character", "--help"])
        self.assertIn(
            "rig rig a puppet character from the layered PSD of its brief", words(actions)
        )
        _, usage, _ = run_main(["character", "rig", "--help"])
        described = words(usage)
        self.assertTrue(
            described.startswith(
                "usage: animonio character rig [-h] --characters DIR --engines FILE ID "
            )
        )
        for line in (
            "ID the character id",
            "--characters DIR the directory that holds the characters",
            "--engines FILE the engines file",
        ):
            with self.subTest(line=line):
                self.assertIn(line, described)

    def test_a_puppet_is_rigged_from_the_command_line(self) -> None:
        self.write_engines()
        self.assertEqual(
            self.rig(),
            (0, f"{self.directory}: rigged as a puppet on a 96x96 canvas\n", ""),
        )
        self.assertEqual([live2d for _, _, live2d in self.rigger.converted], [False])
        self.assertEqual(load(self.store, "mia").definition.kind, "puppet")

    def test_the_engines_file_lets_rig_write_the_live2d_model(self) -> None:
        self.write_engines(cubism=True)
        self.assertEqual(self.rig()[0], 0)
        self.assertEqual([live2d for _, _, live2d in self.rigger.converted], [True])
        self.assertTrue((self.directory / "puppet" / "live2d.zip").is_file())

    def test_warnings_of_image2live2d_go_to_standard_error(self) -> None:
        self.write_engines()
        self.rigger.reasons.extend(["lint:mesh_too_coarse", "sweep:fold"])
        code, _, stderr = self.rig()
        self.assertEqual(code, 0)
        self.assertEqual(
            stderr,
            f"{self.directory}: image2live2d warns about lint:mesh_too_coarse\n"
            f"{self.directory}: image2live2d warns about sweep:fold\n",
        )

    def test_a_broken_engines_file_is_reported(self) -> None:
        self.engines.write_text("engines: {}\n", encoding="utf-8")
        code, stdout, stderr = self.rig()
        self.assertEqual((code, stdout), (1, ""))
        self.assertEqual(
            stderr,
            f"{self.engines}: engines: Dictionary should have at least 1 item after validation, "
            "not 0\n",
        )

    def test_character_problems_are_reported_with_their_paths(self) -> None:
        self.write_engines()
        (self.directory / "mia.psd").unlink()
        code, stdout, stderr = self.rig()
        self.assertEqual((code, stdout), (1, ""))
        self.assertEqual(
            stderr,
            f"{self.directory / 'mia.psd'}: is missing; "
            "save the character's layers there as a layered PSD\n",
        )


class AssistantCommandTest(unittest.TestCase):
    root: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.store = self.root / "characters"
        self.parts = self.root / "parts"
        write_style(self.parts, "flat")
        self.engines = self.root / "engines.yml"

    def write_engines(self, url: str | None, retries: int = 0) -> None:
        speech = {"speech": {"url": "http://speech:8000", "timeout": 5, "models": {"k": KOKORO}}}
        assistant = {"url": url, "model": "qwen3:4b", "timeout": 5, "retries": retries}
        document = {"engines": speech, **({"assistant": assistant} if url else {})}
        self.engines.write_text(yaml.safe_dump(document), encoding="utf-8")

    def command(self, action: str, *arguments: str) -> tuple[object, str, str]:
        argv = ["character", action, "--characters", str(self.store)]
        if action == "describe":
            argv += ["--engines", str(self.engines), "--seed", "7"]
            argv += ["--voice", "speech/kokoro/af_heart"]
        return run_main([*argv, *arguments])

    def test_a_described_recipe_is_printed_accepted_and_built(self) -> None:
        directory = self.store / "red-fox"
        with FakeEngine(always(Reply(200, json.dumps(chat(PARTS)).encode()))) as fake:
            self.write_engines(fake.url)
            code, stdout, stderr = self.command(
                "describe", "--kind", "recipe", "--parts", str(self.parts), "red-fox", ASKED
            )
        self.assertEqual((code, stderr), (0, ""))
        written = (directory / "suggestion.yml").read_text(encoding="utf-8")
        self.assertEqual(
            stdout,
            f"{written}{directory}/suggestion.yml: suggested; run animonio character accept "
            "to keep it\n",
        )
        self.assertEqual(yaml.safe_load(written)["recipe"]["text"], ASKED)
        self.assertEqual(fake.requests[0][1]["options"], {"temperature": 0, "seed": 7})
        self.assertEqual(
            self.command("accept", "red-fox"),
            (0, f"{directory}/recipe.yml: written from suggestion.yml\n", ""),
        )
        built = run_main(
            [
                *("character", "build", "--characters", str(self.store)),
                *("--parts", str(self.parts), "red-fox"),
            ]
        )
        self.assertEqual(built[0], 0)

    def test_a_described_brief_is_accepted_into_generation_yml(self) -> None:
        directory = self.store / "red-fox"
        with FakeEngine(always(Reply(200, json.dumps(chat(PROMPTS)).encode()))) as fake:
            self.write_engines(fake.url)
            code, _, stderr = self.command(
                "describe",
                *("--kind", "generation", "--canvas", "512x768", "--candidates", "4"),
                *("red-fox", ASKED),
            )
        self.assertEqual((code, stderr), (0, ""))
        self.assertEqual(self.command("accept", "red-fox")[0], 0)
        brief = yaml.safe_load((directory / "generation.yml").read_text(encoding="utf-8"))
        self.assertEqual(
            (brief["canvas"], brief["candidates"], brief["poses"], brief["text"]),
            ({"width": 512, "height": 768}, 4, {"waving": "waves with the right paw"}, ASKED),
        )

    def test_the_options_of_a_kind_go_only_with_that_kind(self) -> None:
        self.write_engines("http://llm:11434")
        self.assertEqual(
            self.command("describe", "--kind", "recipe", "--canvas", "512x512", "red-fox", ASKED),
            (
                2,
                "",
                "--parts is required with --kind recipe\n--canvas does not go with --kind recipe\n",
            ),
        )
        self.assertEqual(
            self.command(
                "describe",
                *("--kind", "generation", "--parts", str(self.parts), "--candidates", "2"),
                *("red-fox", ASKED),
            ),
            (
                2,
                "",
                (
                    "--parts does not go with --kind generation\n"
                    "--canvas is required with --kind generation\n"
                ),
            ),
        )

    def test_the_canvas_candidates_and_text_must_be_well_formed(self) -> None:
        canvas = (
            "is not a canvas as WIDTHxHEIGHT, each a multiple of 16 from 256 to 2048, such as "
            "1024x1024"
        )
        for option, value, message in (
            ("--canvas", "500x512", f"argument --canvas: '500x512' {canvas}"),
            ("--canvas", "512", f"argument --canvas: '512' {canvas}"),
            ("--canvas", "axb", f"argument --canvas: 'axb' {canvas}"),
            ("--candidates", "17", "argument --candidates: '17' is more than 16 candidates"),
            ("--candidates", "0", "argument --candidates: '0' is not a whole number above 0"),
        ):
            with self.subTest(option=option, value=value):
                code, _, stderr = self.command(
                    "describe", "--kind", "generation", option, value, "red-fox", ASKED
                )
                self.assertEqual(code, 2)
                self.assertIn(message, stderr)
        code, _, stderr = self.command(
            "describe", "--kind", "recipe", "--parts", str(self.parts), "red-fox", " \t"
        )
        self.assertEqual(code, 2)
        self.assertIn("argument TEXT: the description holds no words", stderr)
        self.assertEqual(cli.candidates_count("16"), 16)

    def test_an_engines_file_without_an_assistant_cannot_describe(self) -> None:
        self.write_engines(None)
        self.assertEqual(
            self.command(
                "describe", "--kind", "recipe", "--parts", str(self.parts), "red-fox", ASKED
            ),
            (1, "", f"{self.engines}: assistant: is required to describe a character\n"),
        )

    def test_assistant_library_and_suggestion_problems_are_printed(self) -> None:
        directory = self.store / "red-fox"
        with FakeEngine(always(Reply(200, json.dumps(chat({})).encode()))) as fake:
            self.write_engines(fake.url)
            code, stdout, stderr = self.command(
                "describe", "--kind", "recipe", "--parts", str(self.parts), "red-fox", ASKED
            )
        self.assertEqual((code, stdout), (1, ""))
        self.assertTrue(
            stderr.startswith(f"{directory}: qwen3:4b gave no fitting answer in 1 try: style: ")
        )
        empty = self.root / "empty"
        self.write_engines("http://llm:11434")
        self.assertEqual(
            self.command("describe", "--kind", "recipe", "--parts", str(empty), "red-fox", ASKED),
            (1, "", f"{empty}: holds no style with a style.yml\n"),
        )
        self.assertEqual(
            self.command("accept", "red-fox"),
            (1, "", f"{directory}/suggestion.yml: is missing; run animonio character describe\n"),
        )


class GenerateCommandTest(unittest.TestCase):
    root: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.workflow = self.root / "draw.yml"
        self.workflow.write_text(
            yaml.safe_dump(
                {
                    "description": "Draws a fox.",
                    "models": {"model.safetensors": "a" * 64},
                    "seed": [{"node": "7", "input": "noise_seed"}],
                    "inputs": {
                        "prompt": {
                            "description": "Prompt.",
                            "type": "text",
                            "targets": [{"node": "4", "input": "text"}],
                        }
                    },
                    "outputs": {"image": {"description": "Image.", "node": "13"}},
                }
            ),
            encoding="utf-8",
        )
        self.workflow.with_suffix(".json").write_text(
            json.dumps(
                {
                    "4": {"class_type": "CLIPTextEncode", "inputs": {"text": ""}},
                    "7": {"class_type": "RandomNoise", "inputs": {"noise_seed": 0}},
                    "11": {"class_type": "SamplerCustomAdvanced", "inputs": {}},
                    "13": {"class_type": "SaveImage", "inputs": {"filename_prefix": "fox"}},
                }
            ),
            encoding="utf-8",
        )
        self.output = self.root / "out"

    def engines(self, url: str | None) -> Path:
        path = self.root / "engines.yml"
        document: dict[str, Any] = {
            "engines": {
                "speech": {"url": "http://speech:8000", "timeout": 5, "models": {"k": KOKORO}}
            }
        }
        if url is not None:
            document["generation"] = {"url": url, "timeout": 5}
        path.write_text(yaml.safe_dump(document), encoding="utf-8")
        return path

    def command(self, url: str | None, *inputs: str) -> tuple[object, str, str]:
        return run_main(
            [
                *(
                    "generate",
                    "--engines",
                    str(self.engines(url)),
                    "--workflow",
                    str(self.workflow),
                ),
                *("--seed", "42", "--output", str(self.output)),
                *(item for given in inputs for item in ("--input", given)),
            ]
        )

    def test_a_workflow_runs_with_progress_and_lists_every_image(self) -> None:
        fake = FakeComfyUI(
            events=succeeded(
                event("executing", node="11"),
                event("progress", node="11", value=2, max=4),
            ),
            histories={PROMPT_ID: ComfyReply(200, history({"13": {"images": [image("fox.png")]}}))},
            files={"fox.png": b"\x89PNG fox"},
        )
        with fake:
            code, stdout, stderr = self.command(fake.url, "prompt=a red fox = clever")
        self.assertEqual(code, 0)
        self.assertEqual(stdout, f"{self.output / 'image-1.png'}: image with seed 42\n")
        self.assertEqual(
            stderr,
            f"{self.workflow}: node 11 (SamplerCustomAdvanced): started\n"
            f"{self.workflow}: node 11 (SamplerCustomAdvanced): step 2 of 4\n",
        )
        self.assertEqual(fake.prompts[0]["prompt"]["4"]["inputs"], {"text": "a red fox = clever"})
        self.assertEqual(fake.prompts[0]["prompt"]["7"]["inputs"], {"noise_seed": 42})
        self.assertEqual((self.output / "image-1.png").read_bytes(), b"\x89PNG fox")

    def test_an_engines_file_without_a_generation_service_is_refused(self) -> None:
        engines = self.root / "engines.yml"
        self.assertEqual(
            self.command(None, "prompt=a fox"),
            (1, "", f"{engines}: generation: is required to run a workflow\n"),
        )
        engines.write_text("engines: {}\n", encoding="utf-8")
        code, stdout, stderr = run_main(
            [
                *("generate", "--engines", str(engines), "--workflow", str(self.workflow)),
                *("--seed", "1", "--output", str(self.output)),
            ]
        )
        self.assertEqual((code, stdout), (1, ""))
        self.assertTrue(stderr.startswith(f"{engines}: engines: "))

    def test_workflow_input_and_service_problems_name_the_workflow(self) -> None:
        url = f"http://127.0.0.1:{closed_port()}"
        self.assertEqual(
            self.command(url, "prompt=a fox", "prompt=a cat"),
            (1, "", f"{self.workflow}: input prompt: is given more than once\n"),
        )
        self.assertEqual(
            self.command(url),
            (1, "", f"{self.workflow}: input prompt: is required\n"),
        )
        self.assertEqual(
            self.command(url, "prompt=a fox"),
            (1, "", f"{self.workflow}: cannot reach ComfyUI: Connection refused\n"),
        )
        graph = self.workflow.with_suffix(".json")
        graph.write_text("[]", encoding="utf-8")
        self.assertEqual(
            self.command(url, "prompt=a fox"), (1, "", f"{graph}: must be a mapping\n")
        )

    def test_inputs_are_name_value_pairs(self) -> None:
        for pair in ("prompt", "=a fox"):
            with self.subTest(pair=pair):
                code, stdout, stderr = self.command("http://comfyui:8188", pair)
                self.assertEqual((code, stdout), (2, ""))
                self.assertIn(
                    f"argument --input: {pair!r} is not an input as NAME=VALUE, "
                    "such as prompt=a red fox",
                    stderr,
                )

    def test_the_seed_is_a_whole_number_of_0_or_more(self) -> None:
        code, stdout, stderr = run_main(
            [
                *("generate", "--engines", "e.yml", "--workflow", "w.yml"),
                *("--seed", "-1", "--output", "out"),
            ]
        )
        self.assertEqual((code, stdout), (2, ""))
        self.assertIn("argument --seed: '-1' is not a whole number of 0 or more", stderr)

    def test_the_engines_workflow_seed_and_output_are_required(self) -> None:
        code, _, stderr = run_main(["generate"])
        self.assertEqual(code, 2)
        self.assertIn(
            "the following arguments are required: --engines, --workflow, --seed, --output", stderr
        )


class ParserTest(unittest.TestCase):
    def test_parser_identity(self) -> None:
        parser = cli.build_parser()
        self.assertEqual(parser.prog, "animonio")
        self.assertEqual(parser.description, cli.DESCRIPTION)
        self.assertIsInstance(parser.allow_abbrev, bool)
        self.assertFalse(parser.allow_abbrev)


class ModuleEntryPointTest(unittest.TestCase):
    def test_python_dash_m_exits_with_main_return_code(self) -> None:
        stdout = io.StringIO()
        with (
            mock.patch.object(sys, "argv", ["animonio"]),
            contextlib.redirect_stdout(stdout),
            self.assertRaises(SystemExit) as raised,
        ):
            runpy.run_module("animonio", run_name="__main__")
        self.assertEqual(raised.exception.code, 0)
        self.assertIn(cli.DESCRIPTION, stdout.getvalue())
