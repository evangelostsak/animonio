from __future__ import annotations

import random
import re
import shutil
from typing import TYPE_CHECKING

import yaml
from pydantic import ValidationError

from animonio import textfile
from animonio.character.errors import CharacterError, FileProblem, file_problem, located
from animonio.character.layers import EXTENDED_MOUTHS, LAYERS, REQUIRED
from animonio.character.load import DEFINITION, NOT_AN_ID, load
from animonio.character.parts import HAIR, OUTFIT, SKIN, SVG, library, read_part, styles
from animonio.spec.character import Definition
from animonio.spec.checks import unknown
from animonio.spec.load import parse
from animonio.spec.models import ID_PATTERN
from animonio.spec.problems import Problem, SpecError, from_validation_error
from animonio.spec.recipe import Garment, Hair, Recipe

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from animonio.character.load import Character
    from animonio.character.parts import Library
    from animonio.spec.models import Voice

RECIPE = "recipe.yml"
SVG_NAMESPACE = "http://www.w3.org/2000/svg"
MOUTHS = tuple(
    name.removeprefix("mouth/")
    for name in (*REQUIRED, *EXTENDED_MOUTHS)
    if name.startswith("mouth/")
)

type Part = tuple[Path, dict[str, str]]


def recipe_path(store: Path, character_id: str) -> Path:
    directory = store / character_id
    if not re.fullmatch(ID_PATTERN, character_id):
        raise CharacterError([file_problem(directory, NOT_AN_ID)])
    return directory / RECIPE


def read_recipe(path: Path) -> Recipe:
    try:
        return Recipe.model_validate(parse(path))
    except SpecError as error:
        raise CharacterError(located(path, error.problems)) from None
    except ValidationError as error:
        raise CharacterError(located(path, from_validation_error(error))) from None


def outfit_problems(recipe: Recipe, found: Library) -> list[Problem]:
    slots = found.style.outfit
    missing = [slot for slot in slots if slot not in recipe.outfit]
    problems = (
        [Problem("outfit", f"needs a part for every slot; missing: {', '.join(missing)}")]
        if missing
        else []
    )
    for slot, garment in recipe.outfit.items():
        if slot not in slots:
            problems += unknown(f"outfit.{slot}", "outfit slot", slot, slots)
            continue
        options = found.files(f"outfit/{slot}")
        problems += unknown(f"outfit.{slot}.part", f"{slot}", garment.part, options)
        palette = found.style.colours.outfit
        problems += unknown(f"outfit.{slot}.colour", "outfit colour", garment.colour, palette)
    return problems


def recipe_problems(recipe: Recipe, found: Library) -> list[Problem]:
    colours = found.style.colours
    accessories = found.accessories()
    return [
        *unknown("body", "body type", recipe.body, found.files("body")),
        *unknown("skin", "skin tone", recipe.skin, colours.skin),
        *unknown("face", "face shape", recipe.face, found.files("face")),
        *unknown("hair.style", "hair style", recipe.hair.style, found.folders("hair")),
        *unknown("hair.colour", "hair colour", recipe.hair.colour, colours.hair),
        *unknown("eyes", "eyes", recipe.eyes, found.folders("eyes")),
        *unknown("brows", "brows", recipe.brows, found.files("brows")),
        *unknown("mouth", "mouth style", recipe.mouth, found.folders("mouth")),
        *outfit_problems(recipe, found),
        *(
            problem
            for index, accessory in enumerate(recipe.accessories)
            for problem in unknown(f"accessories[{index}]", "accessory", accessory, accessories)
        ),
    ]


def plan(recipe: Recipe, found: Library) -> dict[str, list[Part]]:
    root, colours = found.directory, found.style.colours
    base = {SKIN: colours.skin[recipe.skin], HAIR: colours.hair[recipe.hair.colour]}
    worn = found.accessories()

    def accessories(layer: str) -> list[Part]:
        return [
            (root / "accessories" / layer / f"{name}{SVG}", base)
            for name in recipe.accessories
            if worn[name] == layer
        ]

    hair = root / "hair" / recipe.hair.style
    back = hair / f"back{SVG}"
    outfit = [
        (
            root / "outfit" / slot / f"{recipe.outfit[slot].part}{SVG}",
            {**base, OUTFIT: colours.outfit[recipe.outfit[slot].colour]},
        )
        for slot in found.style.outfit
    ]
    eyes = root / "eyes" / recipe.eyes
    return {
        "body": [(root / "body" / f"{recipe.body}{SVG}", base), *outfit, *accessories("body")],
        "head": [
            *([(back, base)] if back.is_file() else []),
            (root / "face" / f"{recipe.face}{SVG}", base),
            (root / "brows" / f"{recipe.brows}{SVG}", base),
            (hair / f"front{SVG}", base),
            *accessories("head"),
        ],
        "eyes-open": [(eyes / f"open{SVG}", base), *accessories("eyes")],
        "eyes-closed": [(eyes / f"closed{SVG}", base), *accessories("eyes")],
        **{
            f"mouth/{shape}": [(root / "mouth" / recipe.mouth / f"{shape}{SVG}", base)]
            for shape in MOUTHS
        },
    }


def layer(found: Library, elements: Sequence[str]) -> str:
    canvas = found.style.canvas
    width, height = canvas.width, canvas.height
    head = (
        f'<svg xmlns="{SVG_NAMESPACE}" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">\n'
    )
    return head + "".join(f"{element}\n" for element in elements) + "</svg>\n"


def build(store: Path, parts: Path, character_id: str) -> Character:
    """Args:
    store: the directory that holds the characters.
    parts: the parts library, one folder per style.
    character_id: the character whose recipe.yml is built.

    Returns the built character, after it passed the checks of the character contract.
    """
    path = recipe_path(store, character_id)
    recipe = read_recipe(path)
    known = styles(parts)
    if recipe.style not in known:
        raise CharacterError(located(path, unknown("style", "style", recipe.style, known)))
    found = library(parts, recipe.style)
    problems = recipe_problems(recipe, found)
    if problems:
        raise CharacterError(located(path, problems))
    planned = plan(recipe, found)
    read = {
        name: [read_part(part, found, colours) for part, colours in layout]
        for name, layout in planned.items()
    }
    broken = [
        problem
        for elements in read.values()
        for problem in elements
        if isinstance(problem, FileProblem)
    ]
    if broken:
        raise CharacterError(sorted(set(broken), key=str))
    directory = path.parent
    shutil.rmtree(directory / LAYERS, ignore_errors=True)
    (directory / LAYERS / "mouth").mkdir(parents=True)
    for name, elements in read.items():
        target = directory / LAYERS / f"{name}{SVG}"
        textfile.write(target, layer(found, [str(element) for element in elements]))
    definition = Definition(
        name=recipe.name,
        kind="recipe",
        input=recipe.model_dump(exclude={"name", "voice"}, exclude_none=True),
        voice=recipe.voice,
        canvas=found.style.canvas,
        layer_format="svg",
        anchors=found.style.anchors,
    )
    text = yaml.safe_dump(definition.model_dump(), sort_keys=False)  # pragma: no mutate
    textfile.write(directory / DEFINITION, text)
    return load(store, character_id)


def title(character_id: str) -> str:
    return " ".join(word.capitalize() for word in character_id.split("-"))


def draw(rng: random.Random, options: Sequence[str], folder: Path, what: str) -> str:
    if not options:
        raise CharacterError([file_problem(folder, f"holds no {what}")])
    return rng.choice(options)


def random_recipe(parts: Path, character_id: str, seed: int, voice: Voice) -> Recipe:
    """Args:
    parts: the parts library, one folder per style.
    character_id: the character the recipe is for, whose words become its name.
    seed: the seed of the random choices; the same seed always gives the same recipe.
    voice: the default voice of the character.

    Returns a recipe of parts, colours, and accessories picked from the library.
    """
    # Exception: a recipe needs the same picks from the same seed, not unpredictable ones.
    rng = random.Random(seed)  # noqa: S311
    found = library(parts, draw(rng, styles(parts), parts, "style with a style.yml"))
    root, colours = found.directory, found.style.colours

    def pick(folder: str, options: Sequence[str], what: str) -> str:
        return draw(rng, options, root / folder, what)

    body = pick("body", found.files("body"), "body types")
    skin = rng.choice(sorted(colours.skin))
    face = pick("face", found.files("face"), "face shapes")
    hair = Hair(
        style=pick("hair", found.folders("hair"), "hair styles"),
        colour=rng.choice(sorted(colours.hair)),
    )
    eyes = pick("eyes", found.folders("eyes"), "eyes")
    brows = pick("brows", found.files("brows"), "brows")
    mouth = pick("mouth", found.folders("mouth"), "mouth styles")
    outfit = {
        slot: Garment(
            part=pick(f"outfit/{slot}", found.files(f"outfit/{slot}"), f"{slot} parts"),
            colour=rng.choice(sorted(colours.outfit)),
        )
        for slot in found.style.outfit
    }
    accessories = [name for name in sorted(found.accessories()) if rng.getrandbits(1)]
    return Recipe(
        name=title(character_id),
        voice=voice,
        style=found.directory.name,
        body=body,
        skin=skin,
        face=face,
        hair=hair,
        eyes=eyes,
        brows=brows,
        mouth=mouth,
        outfit=outfit,
        accessories=accessories,
    )


def write_recipe(store: Path, character_id: str, recipe: Recipe) -> Path:
    path = recipe_path(store, character_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = recipe.model_dump(exclude_none=True)
    text = yaml.safe_dump(data, sort_keys=False, allow_unicode=True)  # pragma: no mutate
    textfile.write(path, text)
    return path
