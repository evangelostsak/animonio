from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

from animonio import __version__, textfile
from animonio.character import sheet
from animonio.character.errors import CharacterError
from animonio.character.figure import sheet as figure_sheet
from animonio.character.figure.action import sheet as action_sheet
from animonio.character.figure.action.files import check_action, load_action
from animonio.character.figure.files import Figure
from animonio.character.figure.kinds import load_any
from animonio.character.freeze import freeze
from animonio.character.recipe import RECIPE, random_recipe, write_recipe
from animonio.character.recipe import build as build_character
from animonio.environment.frozen import freeze as freeze_world
from animonio.environment.load import load_world
from animonio.generation.assistant.client import AssistantError
from animonio.generation.assistant.describe import (
    SUGGESTION,
    Description,
    GenerationKind,
    RecipeKind,
    accept,
    dump,
    ollama,
)
from animonio.generation.assistant.describe import describe as describe_character
from animonio.generation.client import GenerationError, Progress, Stepped
from animonio.generation.generate import Request as GenerationRequest
from animonio.generation.generate import generate
from animonio.generation.puppet.rig import IMAGE2LIVE2D, rig
from animonio.generation.studio import Studio, candidates, pick, variants
from animonio.generation.studio import comfyui as comfyui_runner
from animonio.generation.workflow import WorkflowError, load_workflow
from animonio.maintenance import workspace as workspaces
from animonio.pipeline.run import STAGE_NAMES, Console, Request, render_project
from animonio.pipeline.stages import STAGES
from animonio.pipeline.stages import Tools as PipelineTools
from animonio.spec import schema
from animonio.spec.generation import MOST_CANDIDATES, Frame
from animonio.spec.load import load, load_engines
from animonio.spec.models import TEXT_PATTERN, Voice
from animonio.spec.problems import Problem, SpecError
from animonio.stages.audio import ffmpeg, sounds
from animonio.stages.audio.ffmpeg import FFmpegError
from animonio.stages.audio.mix import describe, mix
from animonio.stages.audio.sounds import MixError
from animonio.stages.captions.build import build
from animonio.stages.compose import clips
from animonio.stages.compose.acting import rehearse
from animonio.stages.compose.acting.lively import told
from animonio.stages.compose.acting.lively.files import (
    ACTIONS,
    MOVEMENTS,
    SITUATIONS,
    Library,
    check_situation,
)
from animonio.stages.compose.build import compose
from animonio.stages.compose.inputs import ComposeError, Stores
from animonio.stages.lipsync.rhubarb import LipSyncError
from animonio.stages.lipsync.sync import sync
from animonio.stages.qa import probe
from animonio.stages.qa.probe import ProbeError
from animonio.stages.qa.sheet import SheetError, contact_sheet
from animonio.stages.qa.verify import Tools, VerifyError, verify
from animonio.stages.render.hyperframes import HyperFrames, snapshot
from animonio.stages.render.port import RenderError
from animonio.stages.render.video import CACHE, render
from animonio.stages.speech.client import SpeechError
from animonio.stages.speech.speak import speak
from animonio.stages.timeline.layout import TimelineError, write

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from animonio.character.load import Character
    from animonio.generation.workflow import Workflow
    from animonio.spec.engines import Assistant, Generation

DESCRIPTION = "Render animated videos with text-to-speech narration from a project file."
# Exception: every other directory has to be named, but only a project with an environment needs
# this one, and one without the environment that it names fails with the path it looked for.
ENVIRONMENTS = Path("environments")
# Exception: the dummies are not part of the installed package, so workspace new copies them from
# the checkout that it is run in, and fails with the path it looked for anywhere else.
CHECKOUT = Path()
KIND_OPTIONS = {"recipe": ("parts",), "generation": ("canvas", "candidates")}


def strict(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    parser.allow_abbrev = False  # pragma: no mutate
    return parser


def positive(value: str) -> int:
    if not value.isdecimal() or int(value) < 1:
        message = f"{value!r} is not a whole number above 0"
        raise argparse.ArgumentTypeError(message)
    return int(value)


def mp4(value: str) -> Path:
    if not value.endswith(".mp4"):
        message = f"{value!r} does not end in .mp4"
        raise argparse.ArgumentTypeError(message)
    return Path(value)


def add_render_command(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    renderer = strict(
        commands.add_parser(
            "render",
            help="run every stage from the project file to a verified MP4 with captions, "
            "a poster, and a report",
        )
    )
    renderer.add_argument(
        "--engines", type=Path, required=True, metavar="FILE", help="the engines file"
    )
    renderer.add_argument(
        "--characters",
        type=Path,
        required=True,
        metavar="DIR",
        help="the directory that holds the characters",
    )
    renderer.add_argument(
        "--work",
        type=Path,
        required=True,
        metavar="DIR",
        help="the work directory that holds the output, stamp, and log of every stage",
    )
    renderer.add_argument(
        "--workers",
        type=positive,
        required=True,
        metavar="N",
        help="the number of browsers that render frames in parallel",
    )
    renderer.add_argument(
        "--output",
        type=mp4,
        required=True,
        metavar="FILE",
        help="the MP4 file to deliver, with its captions, poster, and report next to it",
    )
    renderer.add_argument(
        "--from",
        dest="start",
        choices=STAGE_NAMES,
        metavar="STAGE",
        help=f"run this stage and every later one even when unchanged: {', '.join(STAGE_NAMES)}",
    )
    add_environments(renderer)
    add_library(renderer)
    renderer.add_argument("project", type=Path, help="the project file")


def seed(value: str) -> int:
    if not value.isdecimal():
        message = f"{value!r} is not a whole number of 0 or more"
        raise argparse.ArgumentTypeError(message)
    return int(value)


def assignment(value: str) -> tuple[str, str]:
    name, separator, given = value.partition("=")
    if not separator or not name:
        message = f"{value!r} is not an input as NAME=VALUE, such as prompt=a red fox"
        raise argparse.ArgumentTypeError(message)
    return name, given


def add_generate_command(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    generator = strict(
        commands.add_parser(
            "generate", help="run an image generation workflow on ComfyUI and download its images"
        )
    )
    generator.add_argument(
        "--engines", type=Path, required=True, metavar="FILE", help="the engines file"
    )
    generator.add_argument(
        "--workflow",
        type=Path,
        required=True,
        metavar="FILE",
        help="the workflow declaration, next to its API-format graph",
    )
    generator.add_argument(
        "--seed", type=seed, required=True, metavar="N", help="the seed of every noise node"
    )
    generator.add_argument(
        "--input",
        type=assignment,
        action="append",
        metavar="NAME=VALUE",
        help="a value of the workflow, once per input",
    )
    generator.add_argument(
        "--output",
        type=Path,
        required=True,
        metavar="DIR",
        help="the directory that receives the images",
    )


def voice(value: str) -> Voice:
    try:
        engine, model, name = value.split("/")
        return Voice(engine=engine, model=model, voice=name)
    except ValueError:
        message = f"{value!r} is not a voice as engine/model/voice, such as speech/kokoro/af_heart"
        raise argparse.ArgumentTypeError(message) from None


def add_recipe_commands(actions: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    builder = strict(
        actions.add_parser(
            "build", help="assemble the layers of a character from its recipe and the parts"
        )
    )
    roller = strict(actions.add_parser("random", help="write a recipe of parts picked at random"))
    for parser in (builder, roller):
        parser.add_argument(
            "--characters",
            type=Path,
            required=True,
            metavar="DIR",
            help="the directory that holds the characters",
        )
        parser.add_argument(
            "--parts",
            type=Path,
            required=True,
            metavar="DIR",
            help="the parts library, one folder per style",
        )
        parser.add_argument("id", metavar="ID", help="the character id")
    roller.add_argument(
        "--seed", type=seed, required=True, metavar="N", help="the seed of the random choices"
    )
    roller.add_argument(
        "--voice",
        type=voice,
        required=True,
        metavar="ENGINE/MODEL/VOICE",
        help="the default voice of the character",
    )


def canvas(value: str) -> Frame:
    try:
        width, height = value.split("x")
        return Frame(width=int(width), height=int(height))
    except ValueError:
        message = (
            f"{value!r} is not a canvas as WIDTHxHEIGHT, each a multiple of 16 from 256 to 2048, "
            "such as 1024x1024"
        )
        raise argparse.ArgumentTypeError(message) from None


def candidates_count(value: str) -> int:
    number = positive(value)
    if number > MOST_CANDIDATES:
        message = f"{value!r} is more than {MOST_CANDIDATES} candidates"
        raise argparse.ArgumentTypeError(message)
    return number


def words(value: str) -> str:
    if not re.search(TEXT_PATTERN, value):
        message = "the description holds no words"
        raise argparse.ArgumentTypeError(message)
    return value


def add_assistant_commands(actions: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    describer = strict(
        actions.add_parser(
            "describe", help="suggest a recipe or generation brief from the owner's words"
        )
    )
    accepter = strict(
        actions.add_parser(
            "accept", help="write the suggestion of a character to recipe.yml or generation.yml"
        )
    )
    for parser in (describer, accepter):
        parser.add_argument(
            "--characters",
            type=Path,
            required=True,
            metavar="DIR",
            help="the directory that holds the characters",
        )
    describer.add_argument(
        "--engines", type=Path, required=True, metavar="FILE", help="the engines file"
    )
    describer.add_argument(
        "--kind", choices=tuple(KIND_OPTIONS), required=True, help="what to suggest"
    )
    describer.add_argument(
        "--seed", type=seed, required=True, metavar="N", help="the seed of the first answer"
    )
    describer.add_argument(
        "--voice",
        type=voice,
        required=True,
        metavar="ENGINE/MODEL/VOICE",
        help="the default voice of the character",
    )
    describer.add_argument(
        "--parts",
        type=Path,
        metavar="DIR",
        help="the parts library, one folder per style; only and always with --kind recipe",
    )
    describer.add_argument(
        "--canvas",
        type=canvas,
        metavar="WIDTHxHEIGHT",
        help="the size of the candidates and every layer; only and always with --kind generation",
    )
    describer.add_argument(
        "--candidates",
        type=candidates_count,
        metavar="N",
        help="the number of candidate base images; only and always with --kind generation",
    )
    for parser in (describer, accepter):
        parser.add_argument("id", metavar="ID", help="the character id")
    describer.add_argument(
        "text", type=words, metavar="TEXT", help="the owner's description of the character"
    )


def add_studio_commands(actions: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    drawer = strict(
        actions.add_parser(
            "generate", help="draw candidate base images of a character from its generation.yml"
        )
    )
    picker = strict(
        actions.add_parser("pick", help="pick a candidate as the base of a generated character")
    )
    maker = strict(
        actions.add_parser(
            "variants", help="make every layer of a generated character from its picked base"
        )
    )
    for parser in (drawer, picker, maker):
        parser.add_argument(
            "--characters",
            type=Path,
            required=True,
            metavar="DIR",
            help="the directory that holds the characters",
        )
    for parser in (drawer, maker):
        parser.add_argument(
            "--engines", type=Path, required=True, metavar="FILE", help="the engines file"
        )
        parser.add_argument(
            "--workflows",
            type=Path,
            required=True,
            metavar="DIR",
            help="the directory that holds the workflows",
        )
    drawer.add_argument(
        "--seed", type=seed, required=True, metavar="N", help="the seed of the first candidate"
    )
    maker.add_argument(
        "--seed", type=seed, required=True, metavar="N", help="the seed of every edit"
    )
    maker.add_argument(
        "--only",
        action="append",
        metavar="LAYER",
        help="a variant layer to make again, once per layer, such as mouth/d",
    )
    for parser in (drawer, picker, maker):
        parser.add_argument("id", metavar="ID", help="the character id")
    picker.add_argument(
        "candidate", type=positive, metavar="CANDIDATE", help="the number of the candidate"
    )
    rigger = strict(
        actions.add_parser("rig", help="rig a puppet character from the layered PSD of its brief")
    )
    rigger.add_argument(
        "--characters",
        type=Path,
        required=True,
        metavar="DIR",
        help="the directory that holds the characters",
    )
    rigger.add_argument(
        "--engines", type=Path, required=True, metavar="FILE", help="the engines file"
    )
    rigger.add_argument("id", metavar="ID", help="the character id")


def add_character_commands(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    character = commands.add_parser(
        "character", help="describe, build, generate, validate, review, and freeze characters"
    )
    actions = character.add_subparsers(dest="action", metavar="ACTION", required=True)
    add_recipe_commands(actions)
    add_studio_commands(actions)
    add_assistant_commands(actions)
    validate = strict(
        actions.add_parser("validate", help="check a character against the character contract")
    )
    review = strict(
        actions.add_parser(
            "sheet",
            help="write a contact sheet of every mouth, eye state, pose, and brow, or of every "
            "view, expression, hand shape, device, and joint of a 3D character",
        )
    )
    store = strict(actions.add_parser("freeze", help="store the next immutable character version"))
    for parser in (validate, review, store):
        parser.add_argument(
            "--characters",
            type=Path,
            required=True,
            metavar="DIR",
            help="the directory that holds the characters",
        )
        parser.add_argument("id", metavar="ID", help="the character id")
    review.add_argument(
        "--output", type=Path, required=True, metavar="FILE", help="the SVG file to write"
    )


def add_action_commands(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    movement = commands.add_parser(
        "action", help="validate and review the actions of 3D characters"
    )
    actions = movement.add_subparsers(dest="action", metavar="ACTION", required=True)
    validate = strict(
        actions.add_parser(
            "validate", help="check an action against the bones, their limits, and its own times"
        )
    )
    review = strict(
        actions.add_parser(
            "sheet", help="write a row of frames from the front and one from the side"
        )
    )
    review.add_argument(
        "--characters",
        type=Path,
        required=True,
        metavar="DIR",
        help="the directory that holds the characters",
    )
    review.add_argument(
        "--character",
        required=True,
        metavar="ID",
        help="the 3D character that plays the action",
    )
    review.add_argument(
        "--output", type=Path, required=True, metavar="FILE", help="the SVG file to write"
    )
    for parser in (validate, review):
        add_library(parser)
        parser.add_argument(
            "name", metavar="NAME", help="the name of an action, or the path of a .yml file"
        )


def add_situation_commands(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    situation = commands.add_parser("situation", help="validate the situations of 3D characters")
    actions = situation.add_subparsers(metavar="ACTION", required=True)
    parser = strict(
        actions.add_parser(
            "validate", help="check a situation and its small movements for every skeleton"
        )
    )
    add_library(parser)
    parser.add_argument("name", metavar="NAME", help="the name of a situation")


def library(value: str) -> Library:
    if not Path(value).is_dir():
        message = f"{value!r} is no folder"
        raise argparse.ArgumentTypeError(message)
    return Library(Path(value))


def add_library(parser: argparse.ArgumentParser) -> None:
    # Exception: most projects name only what comes with Animonio, and one that names a file of a
    # workspace that was left out fails with the name.
    parser.add_argument(
        "--workspace",
        type=library,
        default=Library(None),
        dest="library",
        metavar="DIR",
        help=f"the workspace whose {ACTIONS}/, {MOVEMENTS}/, and {SITUATIONS}/ have a name too",
    )


def add_environments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--environments",
        type=Path,
        default=ENVIRONMENTS,
        metavar="DIR",
        help=f"the directory that holds the environments ({ENVIRONMENTS}/ when left out)",
    )


def add_environment_commands(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    environment = commands.add_parser(
        "environment", help="validate and freeze the environments of scenes"
    )
    actions = environment.add_subparsers(dest="action", metavar="ACTION", required=True)
    for name, text in (
        ("validate", "check an environment, its files, and the records of what made them"),
        ("freeze", "store the next immutable environment version"),
    ):
        parser = strict(actions.add_parser(name, help=text))
        add_environments(parser)
        parser.add_argument("id", metavar="ID", help="the environment id")


def add_workspace_commands(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    space = commands.add_parser(
        "workspace", help="create and check the folder that holds everything you make"
    )
    actions = space.add_subparsers(dest="action", metavar="ACTION", required=True)
    creator = strict(
        actions.add_parser(
            "new", help="create a workspace with the public dummies, the forest, and the examples"
        )
    )
    creator.add_argument(
        "--source",
        type=Path,
        default=CHECKOUT,
        metavar="DIR",
        help="the folder of Animonio to copy from (the current folder when left out)",
    )
    checker = strict(
        actions.add_parser(
            "check",
            help="check every frozen version against its manifest, every action, small movement, "
            "and situation, and every project",
        )
    )
    for parser in (creator, checker):
        parser.add_argument("directory", type=Path, metavar="DIR", help="the workspace")


def add_compose_commands(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    composer = strict(
        commands.add_parser(
            "compose", help="write the HTML composition that the renderer turns into frames"
        )
    )
    teller = strict(
        commands.add_parser(
            "acting", help="list what every 3D character does on its own, without rendering"
        )
    )
    teller.add_argument(
        "--seed", type=seed, metavar="N", help="the seed to try instead of that of the project"
    )
    for parser, held in (
        (composer, "the timeline, the cues, and the composition"),
        (teller, "the timeline"),
    ):
        parser.add_argument(
            "--characters",
            type=Path,
            required=True,
            metavar="DIR",
            help="the directory that holds the characters",
        )
        parser.add_argument(
            "--work",
            type=Path,
            required=True,
            metavar="DIR",
            help=f"the work directory that holds {held}",
        )
        add_environments(parser)
        add_library(parser)
        parser.add_argument("project", type=Path, help="the project file")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="animonio", description=DESCRIPTION, allow_abbrev=False)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    validate = strict(
        commands.add_parser(
            "validate", help="check a project file and report every error with its path"
        )
    )
    validate.add_argument(
        "--characters",
        type=Path,
        required=True,
        metavar="DIR",
        help="the directory that holds the characters",
    )
    add_environments(validate)
    add_library(validate)
    validate.add_argument("project", type=Path, help="the project file")
    export = strict(
        commands.add_parser("schema", help="write the JSON Schema of the project file format")
    )
    export.add_argument("--output", type=Path, required=True, help="the schema file to write")
    speaker = strict(
        commands.add_parser("speak", help="speak every line of a project file into its take")
    )
    speaker.add_argument(
        "--engines", type=Path, required=True, metavar="FILE", help="the engines file"
    )
    speaker.add_argument(
        "--work",
        type=Path,
        required=True,
        metavar="DIR",
        help="the work directory that holds the take cache and the takes",
    )
    speaker.add_argument("project", type=Path, help="the project file")
    timeline = strict(
        commands.add_parser("timeline", help="lay out every line and scene from the takes")
    )
    timeline.add_argument(
        "--work",
        type=Path,
        required=True,
        metavar="DIR",
        help="the work directory that holds the takes and the timeline",
    )
    timeline.add_argument("project", type=Path, help="the project file")
    captions = strict(
        commands.add_parser(
            "captions", help="time every word of every take and write SRT and WebVTT captions"
        )
    )
    captions.add_argument(
        "--engines", type=Path, required=True, metavar="FILE", help="the engines file"
    )
    captions.add_argument(
        "--work",
        type=Path,
        required=True,
        metavar="DIR",
        help="the work directory that holds the takes, the timeline, and the captions",
    )
    captions.add_argument("project", type=Path, help="the project file")
    lipsync = strict(
        commands.add_parser(
            "lipsync", help="time the mouth shapes of every line a cutout or puppet speaks"
        )
    )
    lipsync.add_argument(
        "--characters",
        type=Path,
        required=True,
        metavar="DIR",
        help="the directory that holds the characters",
    )
    lipsync.add_argument(
        "--work",
        type=Path,
        required=True,
        metavar="DIR",
        help="the work directory that holds the takes and the mouth cues",
    )
    lipsync.add_argument("project", type=Path, help="the project file")
    add_compose_commands(commands)
    video = strict(
        commands.add_parser("video", help="render the composition into a silent H.264 video")
    )
    video.add_argument(
        "--workers",
        type=positive,
        required=True,
        metavar="N",
        help="the number of browsers that render frames in parallel",
    )
    video.add_argument(
        "--work",
        type=Path,
        required=True,
        metavar="DIR",
        help="the work directory that holds the timeline, the composition, and the video",
    )
    video.add_argument("project", type=Path, help="the project file")
    mixer = strict(
        commands.add_parser(
            "mix", help="mix the takes and all other sounds into one track at the target loudness"
        )
    )
    mixer.add_argument(
        "--work",
        type=Path,
        required=True,
        metavar="DIR",
        help="the work directory that holds the takes, the timeline, the stems, and the mix",
    )
    mixer.add_argument("project", type=Path, help="the project file")
    checker = strict(
        commands.add_parser(
            "verify", help="check a rendered video against its project and report every finding"
        )
    )
    checker.add_argument(
        "--work",
        type=Path,
        required=True,
        metavar="DIR",
        help="the work directory that holds the timeline, the stems, and the composition",
    )
    checker.add_argument("video", type=Path, help="the MP4 file to check")
    checker.add_argument("project", type=Path, help="the project file")
    reviewer = strict(
        commands.add_parser(
            "sheet",
            help="write a contact sheet with a thumbnail, the text, and the times of every line",
        )
    )
    reviewer.add_argument(
        "--work",
        type=Path,
        required=True,
        metavar="DIR",
        help="the work directory that holds the timeline and receives the thumbnails",
    )
    reviewer.add_argument(
        "--output", type=Path, required=True, metavar="FILE", help="the SVG file to write"
    )
    reviewer.add_argument("video", type=Path, help="the MP4 file to take the thumbnails from")
    reviewer.add_argument("project", type=Path, help="the project file")
    add_render_command(commands)
    add_character_commands(commands)
    add_action_commands(commands)
    add_situation_commands(commands)
    add_environment_commands(commands)
    add_workspace_commands(commands)
    add_generate_command(commands)
    return parser


def report(path: Path, error: SpecError) -> int:
    sys.stderr.writelines(f"{path}: {problem}\n" for problem in error.problems)
    return 1


def validate(arguments: argparse.Namespace) -> int:
    project = arguments.project
    try:
        loaded = load(project)
    except SpecError as error:
        return report(project, error)
    unreadable = [
        *clips.problems(loaded, project.parent, probe.run),
        *sounds.problems(loaded, project.parent, probe.run),
    ]
    if unreadable:
        return report(project, SpecError(unreadable))
    stores = Stores(arguments.characters, arguments.environments, arguments.library)
    unfrozen = rehearse.unfrozen(loaded, stores)
    if unfrozen:
        return character_problems(CharacterError(unfrozen))
    try:
        rehearse.owned(loaded, stores)
    except CharacterError as error:
        return character_problems(error)
    wrong = rehearse.problems(loaded, stores)
    if wrong:
        return report(project, SpecError(wrong))
    sys.stdout.write(f"{project}: valid\n")
    return 0


def export(arguments: argparse.Namespace) -> int:
    textfile.write(arguments.output, schema.render())
    return 0


def speak_lines(arguments: argparse.Namespace) -> int:
    try:
        engines = load_engines(arguments.engines)
    except SpecError as error:
        return report(arguments.engines, error)
    try:
        spoken = speak(load(arguments.project), engines, arguments.work)
    except SpecError as error:
        return report(arguments.project, error)
    except SpeechError as error:
        sys.stderr.write(f"{arguments.project}: {error}\n")
        return 1
    cached = spoken.takes - spoken.synthesised
    sys.stdout.write(
        f"{spoken.manifest}: {spoken.synthesised} synthesised, {cached} from the cache\n"
    )
    return 0


def lay_out(arguments: argparse.Namespace) -> int:
    try:
        written = write(load(arguments.project), arguments.work)
    except SpecError as error:
        return report(arguments.project, error)
    except TimelineError as error:
        sys.stderr.write(f"{arguments.project}: {error}\n")
        return 1
    sys.stdout.write(f"{written.path}: {written.report}\n")
    return 0


def caption(arguments: argparse.Namespace) -> int:
    try:
        engines = load_engines(arguments.engines)
    except SpecError as error:
        return report(arguments.engines, error)
    try:
        project = load(arguments.project)
    except SpecError as error:
        return report(arguments.project, error)
    try:
        captioned = build(project, engines, arguments.work)
    except SpecError as error:
        return report(arguments.engines, error)
    except (SpeechError, TimelineError) as error:
        sys.stderr.write(f"{arguments.project}: {error}\n")
        return 1
    limit = project.alignment.max_word_error_rate
    sys.stderr.writelines(
        f"{arguments.project}: line {bad.line}: likely bad take, word error rate "
        f"{bad.word_error_rate:.2f} above {limit:.2f}, heard {bad.heard!r}\n"
        for bad in captioned.bad
    )
    sys.stdout.write(
        f"{captioned.srt}, {captioned.vtt}: "
        f"{captioned.transcribed} transcribed, {captioned.cached} from the cache\n"
    )
    return 0


def character_problems(error: CharacterError) -> int:
    sys.stderr.writelines(f"{problem}\n" for problem in error.problems)
    return 1


def lip_sync(arguments: argparse.Namespace) -> int:
    try:
        synced = sync(load(arguments.project), arguments.characters, arguments.work)
    except SpecError as error:
        return report(arguments.project, error)
    except CharacterError as error:
        return character_problems(error)
    except LipSyncError as error:
        sys.stderr.write(f"{arguments.project}: {error}\n")
        return 1
    sys.stdout.write(
        f"{synced.directory}: {synced.analysed} analysed, {synced.cached} from the cache\n"
    )
    return 0


def composition(arguments: argparse.Namespace) -> int:
    project = arguments.project
    tools = clips.Tools(ffmpeg.run, probe.run)
    stores = Stores(arguments.characters, arguments.environments, arguments.library)
    try:
        composed = compose(load(project), project.parent, stores, arguments.work, tools)
    except SpecError as error:
        return report(project, error)
    except CharacterError as error:
        return character_problems(error)
    except (TimelineError, ComposeError, FFmpegError) as error:
        sys.stderr.write(f"{project}: {error}\n")
        return 1
    sys.stdout.write(f"{composed.directory}: {composed.frames} frames at {composed.fps} fps\n")
    return 0


def acting(arguments: argparse.Namespace) -> int:
    project = arguments.project
    stores = Stores(arguments.characters, arguments.environments, arguments.library)
    try:
        loaded = load(project)
        if arguments.seed is not None:
            loaded = loaded.model_copy(update={"seed": arguments.seed})
        lines = told.lines(loaded, stores, arguments.work)
    except SpecError as error:
        return report(project, error)
    except CharacterError as error:
        return character_problems(error)
    except (TimelineError, ComposeError) as error:
        sys.stderr.write(f"{project}: {error}\n")
        return 1
    sys.stdout.writelines(f"{line}\n" for line in lines)
    return 0


def film(arguments: argparse.Namespace) -> int:
    project, work = arguments.project, arguments.work

    def progress(done: int, total: int) -> None:
        sys.stderr.write(f"{project}: {done} of {total} frames rendered\n")

    renderer = HyperFrames(arguments.workers, work / CACHE)
    try:
        rendered = render(load(project), work, renderer, progress)
    except SpecError as error:
        return report(project, error)
    except (TimelineError, RenderError) as error:
        sys.stderr.write(f"{project}: {error}\n")
        return 1
    sys.stdout.write(f"{rendered.path}: {rendered.frames} frames at {rendered.fps} fps\n")
    return 0


def mixdown(arguments: argparse.Namespace) -> int:
    project = arguments.project
    try:
        mixed = mix(load(project), project.parent, arguments.work, ffmpeg.run)
    except SpecError as error:
        return report(project, error)
    except (TimelineError, MixError, FFmpegError) as error:
        sys.stderr.write(f"{project}: {error}\n")
        return 1
    sys.stdout.write(f"{mixed.path}: {describe(mixed)}\n")
    return 0


def check(arguments: argparse.Namespace) -> int:
    project, work, video = arguments.project, arguments.work, arguments.video

    def capture(composition: Path, times: Sequence[float], output: Path) -> list[Path]:
        return snapshot(composition, times, output, work / CACHE)

    try:
        findings = verify(load(project), work, video, Tools(ffmpeg.run, probe.run, capture))
    except SpecError as error:
        return report(project, error)
    except (TimelineError, VerifyError, ProbeError, FFmpegError, RenderError) as error:
        sys.stderr.write(f"{project}: {error}\n")
        return 1
    sys.stdout.writelines(f"{video}: {line}\n" for line in findings.measured)
    sys.stderr.writelines(f"{video}: warning: {warning}\n" for warning in findings.warnings)
    sys.stderr.writelines(f"{video}: failed: {failure}\n" for failure in findings.failures)
    if findings.failures:
        return 1
    sys.stdout.write(f"{video}: verified\n")
    return 0


def review(arguments: argparse.Namespace) -> int:
    project, output = arguments.project, arguments.output
    try:
        drawn, count = contact_sheet(load(project), arguments.work, arguments.video, ffmpeg.run)
    except SpecError as error:
        return report(project, error)
    except (TimelineError, SheetError, FFmpegError) as error:
        sys.stderr.write(f"{project}: {error}\n")
        return 1
    textfile.write(output, drawn)
    sys.stdout.write(f"{output}: {count} lines\n")
    return 0


def produce(arguments: argparse.Namespace) -> int:
    project, work = arguments.project, arguments.work

    def capture(composition: Path, times: Sequence[float], output: Path) -> list[Path]:
        return snapshot(composition, times, output, work / CACHE)

    def progress(done: int, total: int) -> None:
        sys.stderr.write(f"{project}: {done} of {total} frames rendered\n")

    def say(line: str) -> None:
        sys.stdout.write(f"{line}\n")

    def warn(line: str) -> None:
        sys.stderr.write(f"{line}\n")

    renderer = HyperFrames(arguments.workers, work / CACHE)
    tools = PipelineTools(ffmpeg.run, probe.run, renderer, capture, ffmpeg.version)
    stores = Stores(arguments.characters, arguments.environments, arguments.library)
    request = Request(project, arguments.engines, stores, work, arguments.output, arguments.start)
    succeeded = render_project(request, tools, Console(say, warn, progress), time.monotonic, STAGES)
    return 0 if succeeded else 1


def recipe(arguments: argparse.Namespace) -> int:
    store, character_id = arguments.characters, arguments.id
    try:
        if arguments.action == "build":
            built = build_character(store, arguments.parts, character_id)
            sys.stdout.write(f"{built.directory}: built from {RECIPE}\n")
            return 0
        drawn = random_recipe(arguments.parts, character_id, arguments.seed, arguments.voice)
        path = write_recipe(store, character_id, drawn)
    except CharacterError as error:
        return character_problems(error)
    sys.stdout.write(f"{path}: drawn with seed {arguments.seed}\n")
    return 0


def photograph(composition: Path, times: Sequence[float], shots: Path) -> list[Path]:
    return snapshot(composition, times, shots, composition.parent / CACHE)


def movement(arguments: argparse.Namespace) -> int:
    name = arguments.name
    try:
        if arguments.action == "validate":
            check_action(name, arguments.library.actions)
            sys.stdout.write(f"{name}: valid\n")
            return 0
        found = load_any(arguments.characters, arguments.character)
        if not isinstance(found, Figure):
            sys.stderr.write(f"{found.directory}: only a 3D character plays actions\n")
            return 1
        action = load_action(name, found.skeleton.kind, arguments.library.actions)
    except CharacterError as error:
        return character_problems(error)
    try:
        drawn = action_sheet.render(found, Path(name).stem, action, photograph)
    except RenderError as error:
        sys.stderr.write(f"{found.directory}: {error}\n")
        return 1
    textfile.write(arguments.output, drawn)
    return 0


def situated(arguments: argparse.Namespace) -> int:
    try:
        check_situation(arguments.name, arguments.library)
    except CharacterError as error:
        return character_problems(error)
    sys.stdout.write(f"{arguments.name}: valid\n")
    return 0


def character_sheet(found: Character | Figure, output: Path) -> int:
    try:
        drawn = (
            figure_sheet.render(found, photograph)
            if isinstance(found, Figure)
            else sheet.render(found)
        )
    except RenderError as error:
        sys.stderr.write(f"{found.directory}: {error}\n")
        return 1
    textfile.write(output, drawn)
    return 0


def character(arguments: argparse.Namespace) -> int:
    action = CHARACTER_ACTIONS.get(arguments.action)
    if action is not None:
        return action(arguments)
    try:
        found = load_any(arguments.characters, arguments.id)
    except CharacterError as error:
        return character_problems(error)
    if arguments.action == "sheet":
        return character_sheet(found, arguments.output)
    if arguments.action == "freeze":
        version = freeze(found)
        sys.stdout.write(f"{version}: frozen as {found.id}@{version.name}\n")
    else:
        sys.stdout.write(f"{found.directory}: valid\n")
    return 0


def surroundings(arguments: argparse.Namespace) -> int:
    try:
        world = load_world(arguments.environments, arguments.id)
    except CharacterError as error:
        return character_problems(error)
    unreadable = clips.footage_problems(world, probe.run)
    if unreadable:
        return character_problems(CharacterError(unreadable))
    if arguments.action == "freeze":
        version = freeze_world(world)
        sys.stdout.write(f"{version}: frozen as {world.id}@{version.name}\n")
    else:
        sys.stdout.write(f"{world.directory}: valid\n")
    return 0


def workspace(arguments: argparse.Namespace) -> int:
    directory = arguments.directory
    try:
        if arguments.action == "new":
            examples = workspaces.create(arguments.source, directory)
            sys.stdout.write(f"{directory}: created with {examples} example projects\n")
            return 0
        frozen, own, projects = workspaces.check(directory)
    except CharacterError as error:
        return character_problems(error)
    sys.stdout.write(
        f"{directory}: {frozen} frozen versions, {own} own files, and {projects} projects "
        "are whole\n"
    )
    return 0


def comfyui(path: Path) -> Generation:
    generation = load_engines(path).generation
    if generation is None:
        raise SpecError([Problem("generation", "is required to run a workflow")])
    return generation


def assistant(path: Path) -> Assistant:
    found = load_engines(path).assistant
    if found is None:
        raise SpecError([Problem("assistant", "is required to describe a character")])
    return found


def misused(arguments: argparse.Namespace) -> list[str]:
    kind = arguments.kind
    wanted = KIND_OPTIONS[kind]
    return [
        f"--{name} is required with --kind {kind}"
        if name in wanted
        else f"--{name} does not go with --kind {kind}"
        for options in KIND_OPTIONS.values()
        for name in options
        if (getattr(arguments, name) is None) == (name in wanted)
    ]


def suggest(arguments: argparse.Namespace) -> int:
    store, character_id = arguments.characters, arguments.id
    problems = misused(arguments)
    if problems:
        sys.stderr.writelines(f"{problem}\n" for problem in problems)
        return 2
    try:
        engine = assistant(arguments.engines)
    except SpecError as error:
        return report(arguments.engines, error)
    kind = (
        RecipeKind(arguments.parts)
        if arguments.kind == "recipe"
        else GenerationKind(arguments.canvas, arguments.candidates)
    )
    description = Description(arguments.text, arguments.voice, arguments.seed)
    try:
        suggestion = describe_character(store, character_id, description, kind, ollama(engine))
    except CharacterError as error:
        return character_problems(error)
    except AssistantError as error:
        sys.stderr.write(f"{store / character_id}: {error}\n")
        return 1
    sys.stdout.write(dump(suggestion))
    path = store / character_id / SUGGESTION
    sys.stdout.write(f"{path}: suggested; run animonio character accept to keep it\n")
    return 0


def keep(arguments: argparse.Namespace) -> int:
    try:
        path = accept(arguments.characters, arguments.id)
    except CharacterError as error:
        return character_problems(error)
    sys.stdout.write(f"{path}: written from {SUGGESTION}\n")
    return 0


def progress(workflow: Workflow, event: Progress) -> None:
    node = f"{workflow.path}: node {event.node} ({event.kind})"
    if isinstance(event, Stepped):
        sys.stderr.write(f"{node}: step {event.step} of {event.steps}\n")
    else:
        sys.stderr.write(f"{node}: started\n")


def pick_base(arguments: argparse.Namespace) -> int:
    store, character_id = arguments.characters, arguments.id
    try:
        chosen = pick(store, character_id, arguments.candidate)
    except CharacterError as error:
        return character_problems(error)
    base = f"candidate {arguments.candidate} with seed {chosen.seed}"
    sys.stdout.write(f"{store / character_id}: {base} is the base\n")
    return 0


def studio(arguments: argparse.Namespace) -> int:
    store, character_id = arguments.characters, arguments.id
    try:
        engine = comfyui(arguments.engines)
    except SpecError as error:
        return report(arguments.engines, error)
    tools = Studio(arguments.workflows, comfyui_runner(engine, progress))
    try:
        if arguments.action == "generate":
            drawn = candidates(store, character_id, arguments.seed, tools)
            lines = [
                f"{path}: candidate {number} with seed {arguments.seed + number - 1}\n"
                for number, path in enumerate(drawn, start=1)
            ]
        else:
            made = variants(store, character_id, arguments.seed, arguments.only or [], tools)
            lines = [f"{made.directory}: {len(made.layers)} layers made\n"]
    except CharacterError as error:
        return character_problems(error)
    except WorkflowError as error:
        sys.stderr.writelines(f"{problem}\n" for problem in error.problems)
        return 1
    except (GenerationError, SpecError) as error:
        sys.stderr.write(f"{store / character_id}: {error}\n")
        return 1
    sys.stdout.writelines(lines)
    return 0


def rigging(arguments: argparse.Namespace) -> int:
    try:
        engines = load_engines(arguments.engines)
    except SpecError as error:
        return report(arguments.engines, error)
    try:
        rigged = rig(arguments.characters, arguments.id, cubism=engines.cubism, rigger=IMAGE2LIVE2D)
    except CharacterError as error:
        return character_problems(error)
    sys.stderr.writelines(
        f"{rigged.directory}: image2live2d warns about {warning}\n" for warning in rigged.warnings
    )
    side = f"{rigged.side}x{rigged.side}"
    sys.stdout.write(f"{rigged.directory}: rigged as a puppet on a {side} canvas\n")
    return 0


def generate_images(arguments: argparse.Namespace) -> int:
    try:
        engine = comfyui(arguments.engines)
    except SpecError as error:
        return report(arguments.engines, error)
    try:
        workflow = load_workflow(arguments.workflow)
    except WorkflowError as error:
        sys.stderr.writelines(f"{problem}\n" for problem in error.problems)
        return 1

    def report_progress(event: Progress) -> None:
        progress(workflow, event)

    request = GenerationRequest(workflow, arguments.input or [], arguments.seed)
    try:
        generated = generate(request, engine, arguments.output, report_progress)
    except SpecError as error:
        return report(workflow.path, error)
    except GenerationError as error:
        sys.stderr.write(f"{workflow.path}: {error}\n")
        return 1
    sys.stdout.writelines(
        f"{path}: {name} with seed {arguments.seed}\n"
        for name, paths in generated.images.items()
        for path in paths
    )
    return 0


CHARACTER_ACTIONS: dict[str, Callable[[argparse.Namespace], int]] = {
    "build": recipe,
    "random": recipe,
    "pick": pick_base,
    "generate": studio,
    "variants": studio,
    "describe": suggest,
    "accept": keep,
    "rig": rigging,
}
COMMANDS: dict[str, Callable[[argparse.Namespace], int]] = {
    "validate": validate,
    "schema": export,
    "speak": speak_lines,
    "timeline": lay_out,
    "captions": caption,
    "lipsync": lip_sync,
    "compose": composition,
    "acting": acting,
    "video": film,
    "mix": mixdown,
    "verify": check,
    "sheet": review,
    "render": produce,
    "character": character,
    "action": movement,
    "situation": situated,
    "environment": surroundings,
    "workspace": workspace,
    "generate": generate_images,
}


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    arguments = parser.parse_args(argv)
    command = COMMANDS.get(arguments.command)
    if command is None:
        parser.print_help()
        return 0
    return command(arguments)
