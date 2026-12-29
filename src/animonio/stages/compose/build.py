from __future__ import annotations

import html
import json
import shutil
import string
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from animonio import textfile
from animonio.character.figure.files import Figure
from animonio.generation.puppet.files import MODEL
from animonio.generation.puppet.model import PuppetError
from animonio.generation.puppet.model import read as read_puppet
from animonio.spec.models import CharacterElement, ImageElement, VideoElement
from animonio.spec.problems import SpecError
from animonio.stages.captions.build import milliseconds
from animonio.stages.captions.cues import cues
from animonio.stages.compose import figure, glyphs
from animonio.stages.compose.acting import footsteps, surround
from animonio.stages.compose.acting.camera import Filmed
from animonio.stages.compose.acting.casting import PUPPET, dressed
from animonio.stages.compose.acting.direct import Role, Scenery, begun
from animonio.stages.compose.acting.lively import calls, told
from animonio.stages.compose.acting.lively.life import life
from animonio.stages.compose.acting.rehearse import gathered, sceneries, settled
from animonio.stages.compose.acting.space import Space
from animonio.stages.compose.acting.stage import filmed_stage, play, stage
from animonio.stages.compose.clips import SUFFIX, Cut, extract
from animonio.stages.compose.inputs import ComposeError, shapes, words
from animonio.stages.compose.puppet import Acting, model, tracks
from animonio.stages.compose.schedule import schedule
from animonio.stages.compose.tracks import (
    Spoken,
    Video,
    breathing,
    clip_frames,
    eyes,
    motion,
    mouth_layer,
    mouths,
    poses,
    resting_mouth,
    window,
)
from animonio.stages.lipsync.sync import LIP_SYNCED
from animonio.stages.timeline.layout import read

if TYPE_CHECKING:
    from collections.abc import Mapping

    from animonio.character.load import Character
    from animonio.environment.load import Footage, World
    from animonio.spec.models import Clip, Element, Project, Scene, TextElement
    from animonio.stages.compose.acting.lively.files import Library
    from animonio.stages.compose.clips import Tools
    from animonio.stages.compose.inputs import Stores
    from animonio.stages.timeline.layout import Layout, SceneTime

COMPOSITION = "composition"
INDEX = "index.html"
STATIC = Path(__file__).with_name("static")
COPIED = ("composition.css", "fonts/noto-sans-regular.ttf", "fonts/ofl.txt", "player.js")
PIXI = ("pixi/pixi.min.js", "pixi/mit.txt")
LIBRARY = '<script src="pixi/pixi.min.js"></script>'
TEXT_SIZE = 0.08
CAPTION_SIZE = 0.05
CAPTION_Y = 0.88
MILLISECONDS_PER_SECOND = 1000

type Node = Mapping[str, object]


@dataclass(frozen=True)
class Composed:
    directory: Path
    frames: int
    fps: int


@dataclass(frozen=True)
class Part:
    markup: str
    nodes: tuple[Node, ...]
    files: dict[str, Path]
    made: dict[str, bytes]


@dataclass(frozen=True)
class Spot:
    at: str
    node: str
    scene: Scene
    timed: SceneTime


@dataclass(frozen=True)
class Context:
    """Args:
    project: the project.
    source: the directory of the project file, which asset paths start from.
    work: the work directory.
    video: the size and frame rate of the video.
    cast: the characters made of pictures or a puppet, by their id in the project.
    figures: the 3D characters, by their id in the project.
    clips: the pictures of every video clip, by its asset id or by its key in an environment.
    worlds: the environments by their version, such as forest@v1.
    library: the actions, small movements, and situations that have a name.
    """

    project: Project
    source: Path
    work: Path
    video: Video
    cast: dict[str, Character]
    figures: dict[str, Figure]
    clips: dict[str, list[Path]]
    worlds: Mapping[str, World]
    library: Library


def seconds(frames: int, fps: int) -> str:
    return str(round(frames / fps, 6))


def percent(fraction: float) -> str:
    return f"{fraction * 100:g}%"


def placement(x: float, y: float) -> str:
    return f"left: {percent(x)}; top: {percent(y)}"


def font_size(video: Video, share: float) -> str:
    return f"font-size: {round(video.height * share)}px"


def asset(context: Context, name: str) -> tuple[str, dict[str, Path]]:
    relative = context.project.assets[name]
    published = f"assets/{name}{PurePosixPath(relative).suffix}"
    return published, {published: context.source / relative}


def legible(where: str, text: str) -> str:
    lacking = glyphs.missing(text)
    if lacking:
        listed = ", ".join(repr(character) for character in lacking)
        message = (
            f"{where}: {text!r} has characters the bundled font {glyphs.FAMILY} lacks: {listed}"
        )
        raise ComposeError(message)
    return text


def world_cuts(
    project: Project, laid: Layout, worlds: Mapping[str, World]
) -> dict[str, tuple[Footage, int]]:
    """Returns every clip of an environment with the most frames that a scene shows of it."""
    found: dict[str, tuple[Footage, int]] = {}
    for index, scene in enumerate(project.scenes):
        if scene.environment is None:
            continue
        length = laid.scenes[index].end - laid.scenes[index].start
        for name, clip in worlds[scene.environment].clips.items():
            key = surround.clip_key(scene.environment, name)
            _, most = found.get(key, (clip, length))
            found[key] = clip, max(most, length)
    return found


def clip_lengths(project: Project, laid: Layout) -> dict[str, int]:
    spans: list[tuple[str, int]] = []
    for index, scene in enumerate(project.scenes):
        timed = laid.scenes[index]
        if scene.background_video is not None:
            spans.append((scene.background_video.asset, timed.end - timed.start))
        for element in scene.elements:
            if isinstance(element, VideoElement):
                start, end = window(element, timed)
                spans.append((element.asset, end - start))
    return {name: max(length for other, length in spans if other == name) for name, _ in spans}


def spoken(context: Context, spot: Spot, element: CharacterElement) -> list[Spoken]:
    character = context.cast.get(element.character)
    ref = context.project.characters[element.character].ref
    times = {line.id: line for line in spot.timed.lines}
    said: list[Spoken] = []
    for line in (line for line in spot.scene.lines if line.speaker == element.character):
        timing = shapes(context.work, line.id)
        lacking = sorted(
            {
                shape
                for _, shape in timing
                if character is not None and mouth_layer(shape) not in character.layers
            }
        )
        if lacking:
            missing = ", ".join(lacking)
            message = f"line {line.id}: {ref} has no mouth {missing}; run animonio lipsync again"
            raise ComposeError(message)
        said.append(Spoken(times[line.id].start, times[line.id].end, timing))
    return said


def role(context: Context, spot: Spot, element: CharacterElement) -> Role:
    character, fps = context.figures[element.character], context.video.fps
    shown = window(element, spot.timed)
    return Role(
        element,
        character,
        dressed(context.project, element, character),
        shown,
        fps,
        begun(spot.at, element, spot.timed, shown, fps),
        spoken(context, spot, element),
        schedule(context.project.seed, spot.node, *shown, fps),
        context.library,
    )


def stage_part(context: Context, scene: Scene, timed: SceneTime, roles: dict[int, Role]) -> Part:
    """Args:
    context: what the composition is made from.
    scene: the scene.
    timed: when it and its lines start and end.
    roles: its 3D characters by the number of their element.

    Returns the one picture that shows all of them, and the environment around them.
    """
    video = context.video
    node, published = f"stage-{scene.id}", f"stages/{scene.id}.json"
    space = Space(video.width / video.height)
    lived = life(context.project.seed, scene, timed, video.fps)
    files = {
        figure.published(role.figure, path): path
        for role in roles.values()
        for path in (role.figure.model, *role.held.values())
    }
    if scene.environment is None:
        data = stage(Scenery(space, scene, roles, lived), video.width, video.height)
    else:
        world = context.worlds[scene.environment]
        clips = {
            name: context.clips[surround.clip_key(scene.environment, name)] for name in world.clips
        }
        scenery = Scenery(space, scene, roles, lived, world.definition)
        cast = {number: play(scenery, number) for number in roles}
        burnt_in = context.project.captions.burn_in
        filmed = Filmed(scenery, cast, timed, video.fps, burnt_in, world)
        data = filmed_stage(filmed, video, surround.surroundings(world, clips, timed))
        files |= surround.files(world, clips)
    track = {
        "id": node,
        "motion": motion(timed.start, timed.end, None, None, video),
        "stage": published,
    }
    return Part(
        f'<canvas id="{node}" class="element figure"></canvas>',
        (track,),
        files,
        {published: json.dumps(data, separators=(",", ":")).encode()},
    )


def puppet_part(
    context: Context, spot: Spot, element: CharacterElement, character: Character
) -> Part:
    ref = context.project.characters[element.character].ref
    try:
        rigged = read_puppet(character.puppet[MODEL])
    except PuppetError as error:
        message = f"{spot.at}.character: {character.puppet[MODEL]} {error}"
        raise ComposeError(message) from None
    data, images = model(rigged, ref)
    fps = context.video.fps
    start, end = window(element, spot.timed)
    switches = [
        (line.start, element.turns[line.id])
        for line in spot.timed.lines
        if line.id in element.turns
    ]
    acting = Acting(
        spoken(context, spot, element),
        schedule(context.project.seed, spot.node, start, end, fps),
        (start, end),
        element.turn,
        switches,
    )
    keys = tracks({parameter.name for parameter in rigged.parameters}, acting, fps)
    folder = f"characters/{character.id}/{character.directory.name}/puppet"
    made = {f"{folder}/model.json": json.dumps(data, separators=(",", ":")).encode()}
    made |= {f"{folder}/textures/{number}.png": image for number, image in enumerate(images)}
    canvas = character.definition.canvas
    markup = (
        f'<div id="{spot.node}" class="element character" '
        f'style="{placement(element.x, element.y)}">'
        f'<canvas class="puppet" width="{canvas.width}" height="{canvas.height}"></canvas></div>'
    )
    track = {
        "id": spot.node,
        "motion": motion(start, end, element.enter, element.exit, context.video),
        "puppet": {"model": f"{folder}/model.json", "params": keys},
    }
    return Part(markup, (track,), {}, made)


def character_part(context: Context, spot: Spot, element: CharacterElement) -> Part:
    character = context.cast[element.character]
    kind = character.definition.kind
    if kind == PUPPET:
        return puppet_part(context, spot, element, character)
    fps = context.video.fps
    node = spot.node
    start, end = window(element, spot.timed)
    lines = {line.id: line for line in spot.timed.lines}
    switches = [(lines[line].start, pose) for line, pose in element.poses.items()]
    timing = schedule(context.project.seed, node, start, end, fps)
    said = spoken(context, spot, element) if kind in LIP_SYNCED else []
    slots = {
        "pose": poses(element.pose, switches),
        "eyes": eyes(timing),
        "mouth": mouths(said, resting_mouth(character.layers), fps),
    }
    stack = [
        *((name, "pose") for name in sorted({name for _, name in slots["pose"]})),
        ("head", None),
        *((name, "eyes") for name in sorted({name for _, name in slots["eyes"]})),
        *((name, "mouth") for name in sorted({name for _, name in slots["mouth"]})),
    ]
    folder = f"characters/{character.id}/{character.directory.name}/layers"
    files: dict[str, Path] = {}
    images: list[str] = []
    for name, slot in stack:
        published = f"{folder}/{name}.{character.definition.layer_format}"
        files[published] = character.layers[name]
        switched = "" if slot is None else f' data-slot="{slot}" data-part="{name}"'
        images.append(f'<img class="layer"{switched} src="{published}" alt="">')
    canvas = character.definition.canvas
    markup = (
        f'<div id="{node}" class="element character" style="{placement(element.x, element.y)}">'
        f'<div class="rig" style="width: {canvas.width}px; height: {canvas.height}px">'
        f"{''.join(images)}</div></div>"
    )
    track = {
        "id": node,
        "motion": motion(start, end, element.enter, element.exit, context.video),
        "slots": slots,
        "breath": breathing(timing, start, end, fps),
    }
    return Part(markup, (track,), files, {})


def image_part(context: Context, spot: Spot, element: ImageElement) -> Part:
    published, files = asset(context, element.asset)
    markup = (
        f'<img id="{spot.node}" class="element image" src="{published}" alt="" '
        f'style="{placement(element.x, element.y)}">'
    )
    start, end = window(element, spot.timed)
    track = {
        "id": spot.node,
        "motion": motion(start, end, element.enter, element.exit, context.video),
    }
    return Part(markup, (track,), files, {})


def first_picture(clip: Clip) -> str:
    return f"assets/{clip.asset}/1{SUFFIX}"


def moving(
    context: Context, clip: Clip, start: int, end: int
) -> tuple[dict[str, object], dict[str, Path]]:
    pictures, folder = context.clips[clip.asset], f"assets/{clip.asset}"
    loops = clip.after_end == "loop"
    frames = clip_frames(start, end, len(pictures), loops=loops)
    track: dict[str, object] = {"folder": folder, "frames": frames}
    return track, {f"{folder}/{picture.name}": picture for picture in pictures}


def video_part(context: Context, spot: Spot, element: VideoElement) -> Part:
    start, end = window(element, spot.timed)
    clip, files = moving(context, element, start, end)
    markup = (
        f'<img id="{spot.node}" class="element clip" src="{first_picture(element)}" alt="" '
        f'style="{placement(element.x, element.y)}">'
    )
    track = {
        "id": spot.node,
        "motion": motion(start, end, element.enter, element.exit, context.video),
        "clip": clip,
    }
    return Part(markup, (track,), files, {})


def text_part(context: Context, spot: Spot, element: TextElement) -> Part:
    text = legible(f"{spot.at}.text", element.text)
    style = f"{placement(element.x, element.y)}; {font_size(context.video, TEXT_SIZE)}"
    markup = f'<div id="{spot.node}" class="element text" style="{style}">{html.escape(text)}</div>'
    start, end = window(element, spot.timed)
    track = {
        "id": spot.node,
        "motion": motion(start, end, element.enter, element.exit, context.video),
    }
    return Part(markup, (track,), {}, {})


def element_part(context: Context, spot: Spot, element: Element) -> Part:
    if isinstance(element, CharacterElement):
        return character_part(context, spot, element)
    if isinstance(element, ImageElement):
        return image_part(context, spot, element)
    if isinstance(element, VideoElement):
        return video_part(context, spot, element)
    return text_part(context, spot, element)


def scene_part(context: Context, index: int, scene: Scene, timed: SceneTime) -> Part:
    spots = [
        Spot(f"scenes[{index}].elements[{number}]", f"element-{scene.id}-{number}", scene, timed)
        for number in range(len(scene.elements))
    ]
    roles = {
        number: role(context, spots[number], element)
        for number, element in enumerate(scene.elements)
        if isinstance(element, CharacterElement) and element.character in context.figures
    }
    # Exception: an environment fills the picture, so everything else has to be drawn after it.
    first = [] if scene.environment is None else [stage_part(context, scene, timed, roles)]
    staged = list(roles)[1:] if scene.environment is None else list(roles)
    children = first + [
        stage_part(context, scene, timed, roles)
        if number in roles
        else element_part(context, spots[number], element)
        for number, element in enumerate(scene.elements)
        if number not in staged
    ]
    files: dict[str, Path] = {}
    made: dict[str, bytes] = {}
    background = ""
    if scene.background is not None:
        published, files = asset(context, scene.background)
        background = f'<img class="background" src="{published}" alt="">'
    node = f"scene-{scene.id}"
    track: dict[str, object] = {
        "id": node,
        "motion": motion(timed.start, timed.end, None, None, context.video),
    }
    if scene.background_video is not None:
        track["clip"], files = moving(context, scene.background_video, timed.start, timed.end)
        source = first_picture(scene.background_video)
        background = f'<img class="background clip" src="{source}" alt="">'
    for child in children:
        files.update(child.files)
        made.update(child.made)
    markup = (
        f'<section id="{node}" class="scene">{background}'
        f"{''.join(child.markup for child in children)}</section>"
    )
    nodes = (track, *(node for child in children for node in child.nodes))
    return Part(markup, nodes, files, made)


def frame(milliseconds: int, fps: int) -> int:
    return round(milliseconds * fps / MILLISECONDS_PER_SECOND)


def caption_part(context: Context, laid: Layout) -> Part:
    project, video = context.project, context.video
    spans = [(line.id, line.start, line.end) for scene in laid.scenes for line in scene.lines]
    timed = words(context.work, [line for line, _, _ in spans])
    every = [
        (line, cue)
        for line, start, end in spans
        for cue in cues(
            timed[line],
            milliseconds(start, video.fps),
            milliseconds(end, video.fps),
            project.captions,
        )
    ]
    style = f"{placement(0.5, CAPTION_Y)}; {font_size(video, CAPTION_SIZE)}"
    markup: list[str] = []
    tracks: list[Node] = []
    for number, (line, cue) in enumerate(every, start=1):
        node = f"caption-{number}"
        text = legible(f"line {line}: caption", "\n".join(cue.rows))
        markup.append(
            f'<div id="{node}" class="element caption" style="{style}">{html.escape(text)}</div>'
        )
        tracks.append(
            {
                "id": node,
                "motion": motion(
                    frame(cue.start, video.fps),
                    frame(cue.end, video.fps),
                    project.captions.enter,
                    project.captions.exit,
                    video,
                ),
            }
        )
    return Part("".join(markup), tuple(tracks), {}, {})


def drawn(parts: list[Part], kind: str) -> bool:
    return any(kind in node for part in parts for node in part.nodes)


def page(context: Context, laid: Layout, parts: list[Part]) -> str:
    video = context.video
    data = {
        "fps": video.fps,
        "frames": laid.frames,
        "nodes": [node for part in parts for node in part.nodes],
    }
    return string.Template(textfile.read(STATIC / INDEX)).substitute(
        width=video.width,
        height=video.height,
        duration=seconds(laid.frames, video.fps),
        fps=video.fps,
        nodes="\n".join(part.markup for part in parts),
        data=json.dumps(data, separators=(",", ":")),
        libraries=(LIBRARY if drawn(parts, "puppet") else "")
        + (figure.import_map() if drawn(parts, "stage") else ""),
    )


def publish(context: Context, laid: Layout) -> Composed:
    parts = [
        scene_part(context, index, scene, laid.scenes[index])
        for index, scene in enumerate(context.project.scenes)
    ]
    if context.project.captions.burn_in:
        parts.append(caption_part(context, laid))
    pixi = PIXI if drawn(parts, "puppet") else ()
    three = figure.THREE if drawn(parts, "stage") else ()
    files = {name: STATIC / name for name in (*COPIED, *pixi, *three)}
    made: dict[str, bytes] = {}
    for part in parts:
        files.update(part.files)
        made.update(part.made)
    directory = context.work / COMPOSITION
    if directory.exists():
        shutil.rmtree(directory)
    for published, origin in sorted(files.items()):
        target = directory / published
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(origin, target)
    for published, data in sorted(made.items()):
        target = directory / published
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    textfile.write(directory / INDEX, page(context, laid, parts))
    return Composed(directory, laid.frames, context.video.fps)


def compose(project: Project, source: Path, stores: Stores, work: Path, tools: Tools) -> Composed:
    """Args:
    project: the project to compose.
    source: the directory of the project file, which asset paths start from.
    stores: the directories that hold the frozen characters and environments, and what has a name.
    work: the work directory that holds the timeline, the cues, and the words, and receives the
        composition, the times of the footsteps, the sounds that the 3D characters make, and what
        they do on their own.
    tools: runs FFmpeg and ffprobe, only for a project that shows clips.

    Returns where the composition is, with its length and frame rate.
    """
    laid = read(project, work)
    video = Video(project.format.fps, project.format.width, project.format.height)
    ensemble = gathered(project, stores)
    actors, worlds = ensemble.actors, ensemble.worlds
    wrong = settled(project, ensemble)
    if wrong:
        raise SpecError(wrong)
    figures = {name: actor for name, actor in actors.items() if isinstance(actor, Figure)}
    flat = {name: actor for name, actor in actors.items() if not isinstance(actor, Figure)}
    cuts = [
        Cut(name, source / project.assets[name], video.fps, frames)
        for name, frames in clip_lengths(project, laid).items()
    ]
    cuts += [
        Cut(key, clip.source, video.fps, frames, clip.fps)
        for key, (clip, frames) in world_cuts(project, laid, worlds).items()
    ]
    with tempfile.TemporaryDirectory(dir=work) as staged:
        clips = {cut.name: extract(tools, cut, Path(staged) / cut.name) for cut in cuts}
        context = Context(
            project, source, work, video, flat, figures, clips, worlds, stores.library
        )
        composed = publish(context, laid)
    directed = sceneries(project, laid, ensemble)
    footsteps.write(directed, work)
    calls.write(directed, work)
    told.write(directed, work)
    return composed
