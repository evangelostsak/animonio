from __future__ import annotations

import base64
import hashlib
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import yaml
from pydantic import BaseModel, ValidationError

from animonio import textfile
from animonio.character.errors import CharacterError, file_problem, located
from animonio.character.layers import LAYERS
from animonio.character.load import DEFINITION, NOT_AN_ID, definition, load
from animonio.generation import cutout, prompts
from animonio.generation.client import GenerationError
from animonio.generation.generate import Request, generate
from animonio.generation.workflow import GRAPH_SUFFIX, WorkflowError, load_workflow
from animonio.spec.character import Canvas, Definition, Made, ModelVersion, Provenance
from animonio.spec.generation import Brief, Candidate, Draft
from animonio.spec.load import parse
from animonio.spec.models import ID_PATTERN
from animonio.spec.problems import Problem, SpecError, from_validation_error

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from PIL import Image

    from animonio.character.load import Character
    from animonio.generation.client import Progress
    from animonio.generation.workflow import Workflow
    from animonio.spec.engines import Generation
    from animonio.spec.generation import Frame, Regions

BRIEF = "generation.yml"
DRAFT = "draft.yml"
CANDIDATES = "candidates"
VARIANTS = "variants"
SHEET = "sheet.svg"
PNG = ".png"
IMAGE = "image"
TEXT = "text-to-image"
REFERENCES = "references-to-image"
EDIT = "edit-in-place"
CUT = "remove-background"
MOUTHS = ("a", "b", "c", "d", "e", "f")
EYES_CLOSED = "eyes-closed"
MOUTH = "mouth/"
POSES = "poses/"
COLUMNS = 4

type Run = Callable[[Workflow, Sequence[tuple[str, str]], int], bytes]


@dataclass(frozen=True)
class Studio:
    workflows: Path
    run: Run

    def workflow(self, name: str) -> Workflow:
        found = load_workflow(self.workflows / f"{name}.yml")
        if IMAGE not in found.declaration.outputs:
            raise WorkflowError([file_problem(found.path, f"needs an output named {IMAGE}")])
        return found


@dataclass(frozen=True)
class Variant:
    raw: Image.Image
    cut: Image.Image


def comfyui(engine: Generation, progress: Callable[[Workflow, Progress], None]) -> Run:
    def run(workflow: Workflow, inputs: Sequence[tuple[str, str]], seed: int) -> bytes:
        def report(event: Progress) -> None:
            progress(workflow, event)

        with tempfile.TemporaryDirectory() as scratch:
            made = generate(Request(workflow, inputs, seed), engine, Path(scratch), report)
            return made.images[IMAGE][0].read_bytes()

    return run


def folder(store: Path, character_id: str) -> Path:
    directory = store / character_id
    if not re.fullmatch(ID_PATTERN, character_id):
        raise CharacterError([file_problem(directory, NOT_AN_ID)])
    return directory


def read[T: BaseModel](path: Path, model: type[T]) -> T:
    try:
        return model.model_validate(parse(path))
    except SpecError as error:
        raise CharacterError(located(path, error.problems)) from None
    except ValidationError as error:
        raise CharacterError(located(path, from_validation_error(error))) from None


def save(path: Path, model: BaseModel) -> None:
    text = yaml.safe_dump(model.model_dump(), sort_keys=False)  # pragma: no mutate
    textfile.write(path, text)


def read_draft(path: Path) -> Draft:
    if not path.is_file():
        raise CharacterError([file_problem(path, "is missing; run animonio character generate")])
    return read(path, Draft)


def size_of(canvas: Frame) -> tuple[int, int]:
    return canvas.width, canvas.height


def made(
    studio: Studio,
    workflow: Workflow,
    inputs: Sequence[tuple[str, str]],
    seed: int,
    size: tuple[int, int],
) -> tuple[bytes, Image.Image]:
    data = studio.run(workflow, inputs, seed)
    name = workflow.path.relative_to(studio.workflows).with_suffix("").as_posix()
    try:
        image = cutout.decode(data)
    except cutout.ImageError as error:
        message = f"{name} made an image that {error}"
        raise GenerationError(message) from None
    if image.size != size:
        found, wanted = "x".join(map(str, image.size)), "x".join(map(str, size))
        message = f"{name} made a {found} image, but the canvas is {wanted}"
        raise GenerationError(message)
    return data, image


def review(entries: Sequence[tuple[Path, Candidate]], canvas: Frame) -> str:
    width, height = canvas.width, canvas.height
    gap, label = width // 16, height // 10
    rows = -(-len(entries) // COLUMNS)
    sheet_width = COLUMNS * (width + gap) + gap
    sheet_height = rows * (height + label + gap) + gap
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {sheet_width} {sheet_height}">',
        f'<rect width="{sheet_width}" height="{sheet_height}" fill="#ffffff"/>',
    ]
    for index, (path, candidate) in enumerate(entries):
        x = gap + index % COLUMNS * (width + gap)
        y = gap + index // COLUMNS * (height + label + gap)
        data = base64.b64encode(path.read_bytes()).decode()
        text = (
            f'<text x="{width // 2}" y="{height + label * 3 // 4}" font-family="sans-serif" '
            f'font-size="{label // 2}" text-anchor="middle">'
            f"candidate {index + 1}, seed {candidate.seed}</text>"
        )
        lines += [
            f'<g transform="translate({x} {y})">',
            f'<image width="{width}" height="{height}" href="data:image/png;base64,{data}"/>',
            text,
            "</g>",
        ]
    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def candidates(store: Path, character_id: str, seed: int, studio: Studio) -> list[Path]:
    """Args:
    store: the directory that holds the characters.
    character_id: the character whose generation.yml describes it.
    seed: the seed of the first candidate; candidate n is drawn with seed + n - 1.
    studio: the workflows and the runner that runs them.

    Returns the candidate images, after the draft and the review sheet are written.
    """
    directory = folder(store, character_id)
    path = directory / BRIEF
    brief = read(path, Brief)
    references = [directory / name for name in brief.references]
    missing = [
        Problem(f"references[{index}]", "is not a file")
        for index, reference in enumerate(references)
        if not reference.is_file()
    ]
    if missing:
        raise CharacterError(located(path, missing))
    name = f"{REFERENCES}/{len(references)}" if references else TEXT
    workflow = studio.workflow(name)
    prompt = prompts.candidate(brief)
    size = size_of(brief.canvas)
    inputs = [
        ("prompt", prompt),
        ("width", str(brief.canvas.width)),
        ("height", str(brief.canvas.height)),
        *((f"reference-{index}", str(path)) for index, path in enumerate(references, start=1)),
    ]
    images = [
        made(studio, workflow, inputs, seed + index, size)[0] for index in range(brief.candidates)
    ]
    target = directory / CANDIDATES
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir()
    entries = []
    for index, data in enumerate(images):
        image_path = target / f"{index + 1}{PNG}"
        image_path.write_bytes(data)
        entries.append((image_path, Candidate(seed=seed + index, workflow=name, prompt=prompt)))
    save(directory / DRAFT, Draft(candidates=[candidate for _, candidate in entries]))
    textfile.write(target / SHEET, review(entries, brief.canvas))
    return [image_path for image_path, _ in entries]


def pick(store: Path, character_id: str, number: int) -> Candidate:
    """Args:
    store: the directory that holds the characters.
    character_id: the character whose draft holds the candidates.
    number: the candidate that becomes the base, counting from 1.

    Returns the picked candidate, after the draft records it and forgets the old regions.
    """
    path = folder(store, character_id) / DRAFT
    draft = read_draft(path)
    count = len(draft.candidates)
    if not 1 <= number <= count:
        message = f"candidate {number} is not in the draft, which holds candidates 1 to {count}"
        raise CharacterError([file_problem(path, message)])
    save(path, draft.model_copy(update={"base": number, "regions": None}))
    return draft.candidates[number - 1]


def plan(brief: Brief) -> dict[str, str]:
    return {
        EYES_CLOSED: prompts.EYES,
        **{f"{MOUTH}{shape}": prompts.mouth(shape) for shape in (*MOUTHS, *brief.mouths)},
        **{f"{POSES}{name}": prompts.pose(action) for name, action in brief.poses.items()},
    }


def base_of(draft: Draft, path: Path) -> int:
    if draft.base is None:
        problem = Problem("base", "no candidate is picked; run animonio character pick")
        raise CharacterError(located(path, [problem]))
    if draft.base > len(draft.candidates):
        problem = Problem("base", f"candidate {draft.base} is not in the draft")
        raise CharacterError(located(path, [problem]))
    return draft.base


def chosen_layers(planned: Mapping[str, str], only: Sequence[str], directory: Path) -> list[str]:
    known = ", ".join(planned)
    unknown = [
        Problem(f"--only {name}", f"is not a variant of the character, which has {known}")
        for name in only
        if name not in planned
    ]
    if unknown:
        raise CharacterError(located(directory / BRIEF, unknown))
    return list(dict.fromkeys(only)) or list(planned)


def kept_regions(draft: Draft, directory: Path) -> Regions:
    if draft.regions is None:
        message = "are not found yet; make every layer before one is made again"
        raise CharacterError(located(directory / DRAFT, [Problem("regions", message)]))
    return draft.regions


def opened(path: Path) -> Image.Image:
    try:
        return cutout.decode(path.read_bytes())
    except OSError as error:
        raise CharacterError([file_problem(path, f"cannot be read: {error.strerror}")]) from None
    except cutout.ImageError as error:
        raise CharacterError([file_problem(path, str(error))]) from None


@dataclass(frozen=True)
class Job:
    studio: Studio
    workflows: Mapping[str, Workflow]
    base: Path
    seed: int
    size: tuple[int, int]


def variant(job: Job, name: str, instruction: str) -> Variant:
    edit = [("instruction", instruction), (IMAGE, str(job.base))]
    data, raw = made(job.studio, job.workflows[EDIT], edit, job.seed, job.size)
    raw_path = job.base.parent.parent / VARIANTS / f"{name.replace('/', '-')}{PNG}"
    raw_path.parent.mkdir(exist_ok=True)
    raw_path.write_bytes(data)
    _, cut = made(job.studio, job.workflows[CUT], [(IMAGE, str(raw_path))], job.seed, job.size)
    return Variant(raw, cut)


def find_regions(
    base: Image.Image,
    made_variants: Mapping[str, Variant],
    shifts: Mapping[str, cutout.Shift],
    directory: Path,
) -> Regions:
    mouths = [name for name in made_variants if name.startswith(MOUTH)]
    try:
        return cutout.regions(
            cutout.change(base, made_variants[EYES_CLOSED].raw, shifts[EYES_CLOSED]),
            [cutout.change(base, made_variants[name].raw, shifts[name]) for name in mouths],
        )
    except cutout.RegionError as error:
        message = f"{error}; run animonio character variants again with another seed"
        raise CharacterError([file_problem(directory / VARIANTS, message)]) from None


def digest(workflow: Workflow) -> str:
    return hashlib.sha256(workflow.path.with_suffix(GRAPH_SUFFIX).read_bytes()).hexdigest()


def provenance(workflows: Mapping[str, Workflow], layers: Mapping[str, Made]) -> Provenance:
    used = {made.workflow for made in layers.values()} | {CUT}
    models = {
        (file, sha) for name in used for file, sha in workflows[name].declaration.models.items()
    }
    return Provenance(
        models=[ModelVersion(name=file, version=sha) for file, sha in sorted(models)],
        seeds=sorted({made.seed for made in layers.values()}),
        workflows={name: digest(workflows[name]) for name in sorted(used)},
        layers=dict(sorted(layers.items())),
    )


def drawn_variants(
    made_variants: Mapping[str, Variant],
    found: Regions,
    shifts: Mapping[str, cutout.Shift],
    size: tuple[int, int],
) -> dict[str, Image.Image]:
    eyes, mouth = cutout.mask(size, found.eyes), cutout.mask(size, found.mouth)
    return {
        name: (
            cutout.moved(made_variant.cut, shifts[name])
            if name.startswith(POSES)
            else cutout.patch(
                made_variant.cut, shifts[name], eyes if name == EYES_CLOSED else mouth
            )
        )
        for name, made_variant in made_variants.items()
    }


def variants(
    store: Path, character_id: str, seed: int, only: Sequence[str], studio: Studio
) -> Character:
    """Args:
    store: the directory that holds the characters.
    character_id: the character whose draft names the picked base.
    seed: the seed of every edit.
    only: the variant layers to make again with the stored regions; empty makes every layer.
    studio: the workflows and the runner that runs them.

    Returns the character, after it passed the checks of the character contract.
    """
    directory = folder(store, character_id)
    brief = read(directory / BRIEF, Brief)
    draft = read_draft(directory / DRAFT)
    number = base_of(draft, directory / DRAFT)
    planned = plan(brief)
    names = chosen_layers(planned, only, directory)
    kept = kept_regions(draft, directory) if only else None
    base_path = directory / CANDIDATES / f"{number}{PNG}"
    base = opened(base_path)
    size = size_of(brief.canvas)
    if base.size != size:
        found_size, wanted = "x".join(map(str, base.size)), "x".join(map(str, size))
        message = f"is {found_size} pixels, but the canvas is {wanted}"
        raise CharacterError([file_problem(base_path, message)])
    chosen = draft.candidates[number - 1]
    workflows = {name: studio.workflow(name) for name in (chosen.workflow, EDIT, CUT)}
    job = Job(studio, workflows, base_path, seed, size)
    made_variants = {name: variant(job, name, planned[name]) for name in names}
    shifts = {
        name: cutout.align(base, made_variant.raw, cutout.whole(base))
        for name, made_variant in made_variants.items()
        if not name.startswith(POSES)
    }
    if kept is not None:
        found = kept
        layers = dict(definition(directory / DEFINITION).provenance.layers)
        drawn: dict[str, Image.Image] = {}
    else:
        found = find_regions(base, made_variants, shifts, directory)
        _, cut = made(studio, workflows[CUT], [(IMAGE, str(base_path))], seed, size)
        source = Made(workflow=chosen.workflow, prompt=chosen.prompt, seed=chosen.seed)
        layers = {"body": source, "eyes-open": source}
        drawn = {
            "body": cut,
            "head": cutout.blank(size),
            "eyes-open": cutout.masked(cut, cutout.mask(size, found.eyes)),
        }
        shutil.rmtree(directory / LAYERS, ignore_errors=True)
    window = cutout.face(found)
    shifts |= {
        name: cutout.align(base, made_variant.raw, window)
        for name, made_variant in made_variants.items()
        if name not in shifts
    }
    drawn |= drawn_variants(made_variants, found, shifts, size)
    layers |= {name: Made(workflow=EDIT, prompt=planned[name], seed=seed) for name in names}
    (directory / LAYERS).mkdir(exist_ok=True)
    for name, image in drawn.items():
        path = directory / LAYERS / f"{name}{PNG}"
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(cutout.encode(cutout.cleared(image)))
    character = Definition(
        name=brief.name,
        kind="generated",
        input=brief.model_dump(exclude={"name", "voice"}, exclude_none=True),
        voice=brief.voice,
        canvas=Canvas(width=size[0], height=size[1]),
        layer_format="png",
        anchors=cutout.anchors(found, size[1]),
        provenance=provenance(workflows, layers),
    )
    save(directory / DEFINITION, character)
    save(directory / DRAFT, draft.model_copy(update={"regions": found}))
    return load(store, character_id)
