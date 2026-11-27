from __future__ import annotations

import shutil
import tempfile
import zipfile
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from image2live2d import convert_layers
from image2live2d.core.decompose import from_layer_dir, from_psd
from image2live2d.preview import render_pose
from PIL import Image

from animonio.character.errors import CharacterError, file_problem
from animonio.character.layers import LAYERS
from animonio.character.load import DEFINITION, load
from animonio.generation import cutout
from animonio.generation.puppet.brief import Brief
from animonio.generation.puppet.files import FOLDER, LIVE2D, MODEL
from animonio.generation.puppet.model import EYES, MOUTH_FORM, MOUTH_OPEN, MOUTHS
from animonio.generation.studio import folder, read, save
from animonio.spec.character import Canvas, Definition
from animonio.spec.generation import Box, Regions

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

BRIEF = "puppet.yml"
SPLIT = "split"
NAME = "model"
STAMP = (1980, 1, 1, 0, 0, 0)
EYE_ROLES = frozenset({"eye_l", "eye_r", "eye_white_l", "eye_white_r", "pupil_l", "pupil_r"})
MOUTH_ROLES = frozenset({"mouth"})
SHUT_EYES = frozenset({"eye_closed_l", "eye_closed_r"})
OPEN_MOUTH = frozenset({"mouth_cavity"})
MISSING = {
    "eyes": "has no layer of the eyes; name every eye layer with the word eye, such as left eye",
    "mouth": "has no layer of the mouth; name it with the word mouth",
}


@dataclass(frozen=True)
class Rigged:
    directory: Path
    side: int
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class Rigger:
    """Args:
    convert: rigs a folder of layers into a puppet, as image2live2d's convert_layers.
    render: draws a rig at parameter values into a square image, as image2live2d's render_pose.
    """

    convert: Callable[..., Any]
    render: Callable[..., Image.Image]


IMAGE2LIVE2D = Rigger(convert_layers, render_pose)


def square(image: Image.Image, side: int) -> Image.Image:
    canvas = cutout.blank((side, side))
    canvas.paste(image, ((side - image.width) // 2, side - image.height))
    return canvas


def split(source: Path, target: Path, scratch: Path) -> tuple[int, frozenset[str]]:
    if not source.is_file():
        message = "is missing; save the character's layers there as a layered PSD"
        raise CharacterError([file_problem(source, message)])
    try:
        stack = from_psd(source, scratch)
    except (OSError, ValueError, AssertionError) as error:
        raise CharacterError([file_problem(source, f"is not a layered PSD: {error}")]) from None
    side = max(stack.canvas_width, stack.canvas_height)
    target.mkdir()
    names = frozenset(Path(layer.texture_path).name for layer in stack.layers)
    for layer in stack.layers:
        with Image.open(layer.texture_path) as image:
            square(image.convert("RGBA"), side).save(target / Path(layer.texture_path).name)
    return side, names


def box(edges: Iterable[tuple[int, int, int, int]]) -> Box:
    found = list(edges)
    return Box(
        left=min(edge[0] for edge in found),
        top=min(edge[1] for edge in found),
        right=max(edge[2] for edge in found),
        bottom=max(edge[3] for edge in found),
    )


def regions(target: Path, source: Path) -> Regions:
    edges: dict[str, list[tuple[int, int, int, int]]] = {"eyes": [], "mouth": []}
    for layer in from_layer_dir(target).layers:
        role = layer.semantic_role.value
        part = "eyes" if role in EYE_ROLES else "mouth" if role in MOUTH_ROLES else None
        if part is None:
            continue
        with Image.open(layer.texture_path) as image:
            bounds = image.getchannel("A").getbbox()
        if bounds is not None:
            edges[part].append(bounds)
    problems = [file_problem(source, MISSING[part]) for part, found in edges.items() if not found]
    if problems:
        raise CharacterError(problems)
    return Regions(eyes=box(edges["eyes"]), mouth=box(edges["mouth"]))


def grown(found: Box, side: int) -> tuple[int, int, int, int]:
    reach = found.bottom - found.top
    return (
        max(0, found.left - reach),
        max(0, found.top - reach),
        min(side, found.right + reach),
        min(side, found.bottom + reach),
    )


def within(image: Image.Image, region: tuple[int, int, int, int]) -> Image.Image:
    layer = cutout.blank(image.size)
    layer.paste(image.crop(region), region[:2])
    return cutout.cleared(layer)


def body(target: Path, side: int) -> Image.Image:
    composite = cutout.blank((side, side))
    for path in sorted(target.glob("*.png")):
        with Image.open(path) as image:
            composite = Image.alpha_composite(composite, image.convert("RGBA"))
    return cutout.cleared(composite)


@dataclass(frozen=True)
class Drawing:
    target: Path
    originals: frozenset[str]
    rigged: Any
    side: int
    render: Callable[..., Image.Image]

    def posed(
        self, show: frozenset[str], hide: frozenset[str], settings: Mapping[str, float]
    ) -> Image.Image:
        stack = from_layer_dir(self.target)

        def drawn(layer: Any) -> bool:
            role = layer.semantic_role.value
            if Path(layer.texture_path).name in self.originals:
                return role not in hide
            return role in show

        chosen = [layer for layer in stack.layers if drawn(layer)]
        return self.render(
            replace(stack, layers=chosen),
            self.rigged.meshes,
            self.rigged.parameters,
            dict(settings),
            res=self.side,
        )


def contract(drawing: Drawing, rest: Image.Image, found: Regions) -> dict[str, Image.Image]:
    side = drawing.side
    eyes, mouth = grown(found.eyes, side), grown(found.mouth, side)
    closed = drawing.posed(SHUT_EYES, EYE_ROLES, dict.fromkeys(EYES, 0.0))
    layers = {
        "body": rest,
        "head": cutout.blank((side, side)),
        "eyes-open": within(rest, eyes),
        "eyes-closed": within(closed, eyes),
    }
    for shape, (opened, form) in MOUTHS.items():
        show = OPEN_MOUTH if opened > 0 else frozenset()
        pose = drawing.posed(show, frozenset(), {MOUTH_OPEN: opened, MOUTH_FORM: form})
        layers[f"mouth/{shape.lower()}"] = within(pose, mouth)
    return layers


def archive(source: Path, target: Path) -> None:
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(path for path in source.rglob("*") if path.is_file()):
            entry = zipfile.ZipInfo(path.relative_to(source).as_posix(), date_time=STAMP)
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o644 << 16
            bundle.writestr(entry, path.read_bytes())


def move_into(source: Path, target: Path) -> None:
    if target.exists():
        shutil.rmtree(target)
    shutil.move(source, target)


def rig(store: Path, character_id: str, *, cubism: bool, rigger: Rigger) -> Rigged:
    directory = folder(store, character_id)
    brief = read(directory / BRIEF, Brief)
    source = directory / brief.layers
    with tempfile.TemporaryDirectory() as scratch:
        work = Path(scratch)
        side, originals = split(source, work / SPLIT, work / "psd")
        found = regions(work / SPLIT, source)
        rest = body(work / SPLIT, side)
        made = rigger.convert(work / SPLIT, work / "rig", name=NAME, live2d=cubism)
        staged = work / FOLDER
        staged.mkdir()
        shutil.copyfile(made.inp_path, staged / MODEL)
        if cubism:
            archive(work / "rig" / f"{NAME}_live2d", staged / LIVE2D)
        layers = work / LAYERS
        drawing = Drawing(work / SPLIT, originals, made.rig, side, rigger.render)
        for name, image in contract(drawing, rest, found).items():
            path = layers / f"{name}.png"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(cutout.encode(image))
        warnings = tuple(made.qa.reasons)
        for name in (SPLIT, FOLDER, LAYERS):
            move_into(work / name, directory / name)
    fields = brief.model_dump(exclude={"name", "voice"}, exclude_none=True)
    save(
        directory / DEFINITION,
        Definition(
            name=brief.name,
            kind="puppet",
            input=fields,
            voice=brief.voice,
            canvas=Canvas(width=side, height=side),
            layer_format="png",
            anchors=cutout.anchors(found, side),
        ),
    )
    load(store, character_id)
    return Rigged(directory, side, warnings)
