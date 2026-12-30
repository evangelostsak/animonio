from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import yaml
from pydantic import BaseModel, ConfigDict, JsonValue, TypeAdapter, ValidationError

from animonio import textfile
from animonio.character.errors import CharacterError, file_problem, located
from animonio.character.load import folder
from animonio.character.parts import library, styles
from animonio.character.recipe import recipe_problems, title, write_recipe
from animonio.generation.assistant.client import AssistantError, chat
from animonio.generation.studio import BRIEF
from animonio.spec.generation import Brief, GenerationSuggestion
from animonio.spec.load import parse
from animonio.spec.models import ID_PATTERN, Id, Text
from animonio.spec.problems import Problem, SpecError, from_validation_error, unknown
from animonio.spec.recipe import Recipe, RecipeSuggestion

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Mapping, Sequence
    from pathlib import Path

    from animonio.character.parts import Library
    from animonio.spec.engines import Assistant
    from animonio.spec.generation import Frame
    from animonio.spec.models import Voice

SUGGESTION = "suggestion.yml"
RECIPE_PROMPT = (
    "You pick the parts of a cartoon character from a parts library so that the character "
    "looks like the author's description. Wherever the description names a part or a colour, "
    "pick exactly that one for exactly that feature or garment. Pick an accessory only when "
    "the description names it. Answer with JSON that fits this JSON Schema:\n"
)
PROMPTS_PROMPT = (
    "You turn the author's description of a cartoon character into prompts for an image model. "
    "Write description as what the character looks like and style as how it is drawn, both in "
    "English. Keep every detail that the description names, such as what kind of creature the "
    "character is, its age, its mood, its clothes, and its colours, and add no detail that it "
    "does not name. Add a pose for every action that the description names, with a lowercase "
    "name such as waving and the action as a short phrase. Answer with JSON that fits this "
    "JSON Schema:\n"
)
RETRY = "The answer does not fit:\n{problems}\nAnswer again with JSON that fits the schema."
TEXT = {"type": "string", "minLength": 1}
SUGGESTIONS: dict[object, type[RecipeSuggestion | GenerationSuggestion]] = {
    "recipe": RecipeSuggestion,
    "generation": GenerationSuggestion,
}
OBJECT = TypeAdapter(dict[str, JsonValue])

type Form = dict[str, Any]
type Ask = Callable[[Sequence[Mapping[str, str]], Form, int], str]


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Pose(Answer):
    name: Id
    action: Text


class Prompts(Answer):
    description: Text
    style: Text
    poses: list[Pose]


@dataclass(frozen=True)
class Model:
    name: str
    retries: int
    ask: Ask


@dataclass(frozen=True)
class Description:
    text: str
    voice: Voice
    seed: int


@dataclass(frozen=True)
class RecipeKind:
    parts: Path


@dataclass(frozen=True)
class GenerationKind:
    canvas: Frame
    candidates: int


@dataclass(frozen=True)
class Question:
    prompt: str
    schema: Form
    text: str


def ollama(engine: Assistant) -> Model:
    def ask(messages: Sequence[Mapping[str, str]], schema: Form, seed: int) -> str:
        return chat(engine, messages, schema, seed)

    return Model(engine.model, engine.retries, ask)


def form(properties: Mapping[str, Form]) -> Form:
    return {
        "type": "object",
        "properties": dict(properties),
        "required": list(properties),
        "additionalProperties": False,
    }


def choice(names: Collection[str]) -> Form:
    return {"enum": sorted(names)}


def style_form(found: Library) -> Form:
    colours = found.style.colours

    def parts(folder_name: str, names: Collection[str], what: str) -> Form:
        if not names:
            raise CharacterError([file_problem(found.directory / folder_name, f"holds no {what}")])
        return choice(names)

    outfit = {
        slot: form(
            {
                "part": parts(f"outfit/{slot}", found.files(f"outfit/{slot}"), f"{slot} parts"),
                "colour": choice(colours.outfit),
            }
        )
        for slot in found.style.outfit
    }
    accessories = found.accessories()
    worn = {"type": "array", "items": choice(accessories), "maxItems": len(accessories)}
    return form(
        {
            "style": {"const": found.directory.name},
            "body": parts("body", found.files("body"), "body types"),
            "skin": choice(colours.skin),
            "face": parts("face", found.files("face"), "face shapes"),
            "hair": form(
                {
                    "style": parts("hair", found.folders("hair"), "hair styles"),
                    "colour": choice(colours.hair),
                }
            ),
            "eyes": parts("eyes", found.folders("eyes"), "eyes"),
            "brows": parts("brows", found.files("brows"), "brows"),
            "mouth": parts("mouth", found.folders("mouth"), "mouth styles"),
            "outfit": form(outfit),
            **({"accessories": worn} if accessories else {}),
        }
    )


def recipe_schema(parts: Path) -> Form:
    known = styles(parts)
    if not known:
        raise CharacterError([file_problem(parts, "holds no style with a style.yml")])
    return {"anyOf": [style_form(library(parts, name)) for name in known]}


PROMPTS_SCHEMA = form(
    {
        "description": TEXT,
        "style": TEXT,
        "poses": {
            "type": "array",
            "items": form({"name": {"type": "string", "pattern": ID_PATTERN}, "action": TEXT}),
        },
    }
)


def answer[T](
    model: Model, question: Question, seed: int, check: Callable[[str], T | list[Problem]]
) -> T:
    """Args:
    model: the model that answers, how often it may answer again, and how it is asked.
    question: the system prompt, the JSON Schema of the answer, and the author's words.
    seed: the seed of the first answer; every further answer adds one.
    check: turns an answer into its result, or into the problems that the next answer fixes.

    Returns the result of the first answer without problems.
    """
    messages = [
        {"role": "system", "content": question.prompt + json.dumps(question.schema)},
        {"role": "user", "content": question.text},
    ]
    problems: list[Problem]
    for attempt in range(model.retries + 1):
        reply = model.ask(messages, question.schema, seed + attempt)
        checked = check(reply)
        if not isinstance(checked, list):
            return checked
        problems = checked
        listed = "\n".join(f"- {problem}" for problem in problems)
        messages += [
            {"role": "assistant", "content": reply},
            {"role": "user", "content": RETRY.format(problems=listed)},
        ]
    tries = model.retries + 1
    found = "; ".join(str(problem) for problem in problems)
    counted = "1 try" if tries == 1 else f"{tries} tries"
    message = f"{model.name} gave no fitting answer in {counted}: {found}"
    raise AssistantError(message)


def recipe_from(reply: str, parts: Path, given: Mapping[str, object]) -> Recipe | list[Problem]:
    try:
        recipe = Recipe.model_validate({**OBJECT.validate_json(reply), **given})
    except ValidationError as error:
        return from_validation_error(error)
    known = styles(parts)
    if recipe.style not in known:
        return unknown("style", "style", recipe.style, known)
    return recipe_problems(recipe, library(parts, recipe.style)) or recipe


def prompts_from(reply: str) -> Prompts | list[Problem]:
    try:
        return Prompts.model_validate_json(reply)
    except ValidationError as error:
        return from_validation_error(error)


def dump(model: BaseModel) -> str:
    data = model.model_dump(exclude_none=True)
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)  # pragma: no mutate


def suggest_recipe(
    character_id: str, description: Description, parts: Path, model: Model
) -> RecipeSuggestion:
    text, seed = description.text, description.seed
    given = {"name": title(character_id), "voice": description.voice, "text": text}

    def fits(reply: str) -> Recipe | list[Problem]:
        return recipe_from(reply, parts, given)

    question = Question(RECIPE_PROMPT, recipe_schema(parts), text)
    recipe = answer(model, question, seed, fits)
    return RecipeSuggestion(kind="recipe", model=model.name, seed=seed, recipe=recipe)


def suggest_brief(
    character_id: str, description: Description, kind: GenerationKind, model: Model
) -> GenerationSuggestion:
    text, seed = description.text, description.seed
    prompts = answer(model, Question(PROMPTS_PROMPT, PROMPTS_SCHEMA, text), seed, prompts_from)
    brief = Brief(
        name=title(character_id),
        voice=description.voice,
        description=prompts.description,
        style=prompts.style,
        canvas=kind.canvas,
        candidates=kind.candidates,
        poses={pose.name: pose.action for pose in prompts.poses},
        text=text,
    )
    return GenerationSuggestion(kind="generation", model=model.name, seed=seed, generation=brief)


def describe(
    store: Path,
    character_id: str,
    description: Description,
    kind: RecipeKind | GenerationKind,
    model: Model,
) -> RecipeSuggestion | GenerationSuggestion:
    """Args:
    store: the directory that holds the characters.
    character_id: the character the suggestion is for, whose words become its name.
    description: the author's words, the character's voice, and the seed of the first answer.
    kind: the parts library of a recipe, or the canvas and candidates of a generation brief.
    model: the model that answers, how often it may answer again, and how it is asked.

    Returns the suggestion, after it is written to suggestion.yml in the character's directory.
    """
    directory = folder(store, character_id)
    suggestion = (
        suggest_recipe(character_id, description, kind.parts, model)
        if isinstance(kind, RecipeKind)
        else suggest_brief(character_id, description, kind, model)
    )
    directory.mkdir(parents=True, exist_ok=True)
    textfile.write(directory / SUGGESTION, dump(suggestion))
    return suggestion


def read_suggestion(path: Path) -> RecipeSuggestion | GenerationSuggestion:
    if not path.is_file():
        raise CharacterError([file_problem(path, "is missing; run animonio character describe")])
    try:
        data = parse(path)
    except SpecError as error:
        raise CharacterError(located(path, error.problems)) from None
    model = SUGGESTIONS.get(data.get("kind") if isinstance(data, dict) else None)
    if model is None:
        raise CharacterError(located(path, [Problem("kind", "must be recipe or generation")]))
    try:
        return model.model_validate(data)
    except ValidationError as error:
        raise CharacterError(located(path, from_validation_error(error))) from None


def accept(store: Path, character_id: str) -> Path:
    """Args:
    store: the directory that holds the characters.
    character_id: the character whose suggestion.yml the author accepts.

    Returns recipe.yml or generation.yml, after the suggestion is written to it and removed.
    """
    path = folder(store, character_id) / SUGGESTION
    suggestion = read_suggestion(path)
    if isinstance(suggestion, RecipeSuggestion):
        target = write_recipe(store, character_id, suggestion.recipe)
    else:
        target = path.parent / BRIEF
        textfile.write(target, dump(suggestion.generation))
    path.unlink()
    return target
