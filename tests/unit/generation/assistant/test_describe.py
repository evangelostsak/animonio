import json
import shutil
import tempfile
import unittest
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from animonio.character.errors import CharacterError
from animonio.character.recipe import build
from animonio.generation.assistant.client import AssistantError
from animonio.generation.assistant.describe import (
    PROMPTS_SCHEMA,
    Description,
    GenerationKind,
    Model,
    RecipeKind,
    accept,
    describe,
    ollama,
    recipe_schema,
)
from animonio.spec.engines import Assistant
from animonio.spec.generation import Brief, Frame, GenerationSuggestion
from animonio.spec.models import Voice
from animonio.spec.recipe import Recipe, RecipeSuggestion
from tests.unit.character.samples.kit import VOICE, recipe, write_style
from tests.unit.stages.speech.fakes import FakeEngine, Reply, always

MODEL = "qwen3:4b"
TEXT = "A tall fox in a green hoodie with glasses and a cap."
RECIPE_PROMPT = (
    "You pick the parts of a cartoon character from a parts library so that the character "
    "looks like the owner's description. Wherever the description names a part or a colour, "
    "pick exactly that one for exactly that feature or garment. Pick an accessory only when "
    "the description names it. Answer with JSON that fits this JSON Schema:\n"
)
PROMPTS_PROMPT = (
    "You turn the owner's description of a cartoon character into prompts for an image model. "
    "Write description as what the character looks like and style as how it is drawn, both in "
    "English. Keep every detail that the description names, such as what kind of creature the "
    "character is, its age, its mood, its clothes, and its colours, and add no detail that it "
    "does not name. Add a pose for every action that the description names, with a lowercase "
    "name such as waving and the action as a short phrase. Answer with JSON that fits this "
    "JSON Schema:\n"
)
PARTS: dict[str, Any] = {
    "style": "flat",
    "body": "slim",
    "skin": "tan",
    "face": "round",
    "hair": {"style": "bun", "colour": "red"},
    "eyes": "dot",
    "brows": "arched",
    "mouth": "simple",
    "outfit": {
        "bottom": {"part": "trousers", "colour": "navy"},
        "top": {"part": "hoodie", "colour": "green"},
    },
    "accessories": ["glasses", "cap"],
}
PROMPTS: dict[str, Any] = {
    "description": "a tall red fox in a green hoodie",
    "style": "flat vector cartoon",
    "poses": [{"name": "waving", "action": "waves with the right paw"}],
}


def closed(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def garment(parts: list[str]) -> dict[str, Any]:
    return closed({"part": {"enum": parts}, "colour": {"enum": ["green", "navy"]}})


def style_schema(name: str, accessories: dict[str, Any]) -> dict[str, Any]:
    return closed(
        {
            "style": {"const": name},
            "body": {"enum": ["broad", "slim"]},
            "skin": {"enum": ["light", "tan"]},
            "face": {"enum": ["round", "square"]},
            "hair": closed(
                {"style": {"enum": ["bun", "short"]}, "colour": {"enum": ["black", "red"]}}
            ),
            "eyes": {"enum": ["dot", "round"]},
            "brows": {"enum": ["arched", "straight"]},
            "mouth": {"enum": ["simple", "wide"]},
            "outfit": closed(
                {"bottom": garment(["skirt", "trousers"]), "top": garment(["hoodie", "shirt"])}
            ),
            **accessories,
        }
    )


ACCESSORIES = {
    "accessories": {
        "type": "array",
        "items": {"enum": ["cap", "glasses", "scarf"]},
        "maxItems": 3,
    }
}


@dataclass
class FakeModel:
    replies: list[str]
    asked: list[tuple[list[dict[str, str]], dict[str, Any], int]] = field(default_factory=list)

    def ask(self, messages: Any, schema: dict[str, Any], seed: int) -> str:
        self.asked.append(([dict(message) for message in messages], schema, seed))
        return self.replies[len(self.asked) - 1]

    def model(self, retries: int = 2) -> Model:
        return Model(MODEL, retries, self.ask)


def reply(document: object) -> str:
    return json.dumps(document)


class Fixture(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        self.parts = self.root / "parts"
        self.flat = write_style(self.parts, "flat")
        self.store = self.root / "characters"
        self.voice = Voice.model_validate(VOICE)

    def description(self, text: str = TEXT, seed: int = 7) -> Description:
        return Description(text, self.voice, seed)

    def suggested(self) -> dict[str, Any]:
        loaded: dict[str, Any] = yaml.safe_load(
            (self.store / "red-fox" / "suggestion.yml").read_text(encoding="utf-8")
        )
        return loaded


class RecipeSchemaTest(Fixture):
    def test_every_style_offers_its_parts_colours_and_accessories(self) -> None:
        write_style(self.parts, "round")
        shutil.rmtree(self.parts / "round" / "accessories")
        self.assertEqual(
            recipe_schema(self.parts),
            {"anyOf": [style_schema("flat", ACCESSORIES), style_schema("round", {})]},
        )

    def test_a_folder_without_parts_and_a_library_without_styles_fail(self) -> None:
        for folder, message in (
            ("body", "holds no body types"),
            ("face", "holds no face shapes"),
            ("hair", "holds no hair styles"),
            ("eyes", "holds no eyes"),
            ("brows", "holds no brows"),
            ("mouth", "holds no mouth styles"),
            ("outfit/top", "holds no top parts"),
        ):
            with self.subTest(folder=folder):
                kept = self.root / "kept"
                shutil.copytree(self.flat / folder, kept)
                shutil.rmtree(self.flat / folder)
                with self.assertRaises(CharacterError) as raised:
                    recipe_schema(self.parts)
                self.assertEqual(
                    [str(problem) for problem in raised.exception.problems],
                    [f"{self.flat / folder}: {message}"],
                )
                shutil.move(kept, self.flat / folder)
        empty = self.root / "empty"
        with self.assertRaises(CharacterError) as raised:
            recipe_schema(empty)
        self.assertEqual(
            [str(problem) for problem in raised.exception.problems],
            [f"{empty}: holds no style with a style.yml"],
        )


class DescribeRecipeTest(Fixture):
    def test_the_answer_becomes_a_recipe_suggestion_with_the_owners_words(self) -> None:
        fake = FakeModel([reply(PARTS)])
        suggestion = describe(
            self.store, "red-fox", self.description(), RecipeKind(self.parts), fake.model()
        )
        drawn = Recipe.model_validate(recipe(name="Red Fox", text=TEXT))
        self.assertEqual(
            suggestion, RecipeSuggestion(kind="recipe", model=MODEL, seed=7, recipe=drawn)
        )
        self.assertEqual(self.suggested(), suggestion.model_dump())
        schema = recipe_schema(self.parts)
        self.assertEqual(
            fake.asked,
            [
                (
                    [
                        {"role": "system", "content": RECIPE_PROMPT + json.dumps(schema)},
                        {"role": "user", "content": TEXT},
                    ],
                    schema,
                    7,
                )
            ],
        )

    def test_an_answer_that_does_not_fit_is_asked_again_with_its_problems(self) -> None:
        wrong = reply({**PARTS, "body": "tall", "hair": {"style": "bun", "colour": "blue"}})
        fake = FakeModel(["{", wrong, reply(PARTS)])
        describe(self.store, "red-fox", self.description(), RecipeKind(self.parts), fake.model())
        self.assertEqual(self.suggested()["recipe"]["body"], "slim")
        self.assertEqual([seed for _, _, seed in fake.asked], [7, 8, 9])
        messages = fake.asked[2][0]
        self.assertEqual(
            messages[2:],
            [
                {"role": "assistant", "content": "{"},
                {
                    "role": "user",
                    "content": (
                        "The answer does not fit:\n"
                        "- Invalid JSON: EOF while parsing an object at line 1 column 1\n"
                        "Answer again with JSON that fits the schema."
                    ),
                },
                {"role": "assistant", "content": wrong},
                {
                    "role": "user",
                    "content": (
                        "The answer does not fit:\n"
                        "- body: unknown body type 'tall', expected one of: broad, slim\n"
                        "- hair.colour: unknown hair colour 'blue', expected one of: black, red\n"
                        "Answer again with JSON that fits the schema."
                    ),
                },
            ],
        )

    def test_answers_that_never_fit_fail_without_a_suggestion(self) -> None:
        last = reply({**PARTS, "body": "tall", "face": "oval"})
        fake = FakeModel([reply([PARTS]), reply({**PARTS, "style": "round"}), last])
        with self.assertRaises(AssistantError) as raised:
            describe(
                self.store,
                "red-fox",
                self.description(),
                RecipeKind(self.parts),
                fake.model(retries=2),
            )
        self.assertEqual(
            str(raised.exception),
            "qwen3:4b gave no fitting answer in 3 tries: "
            "body: unknown body type 'tall', expected one of: broad, slim; "
            "face: unknown face shape 'oval', expected one of: round, square",
        )
        self.assertEqual(
            [fake.asked[index][0][-1]["content"].splitlines()[1] for index in (1, 2)],
            ["- must be a mapping", "- style: unknown style 'round', expected one of: flat"],
        )
        self.assertFalse((self.store / "red-fox").exists())

    def test_the_owners_words_are_kept_as_written_and_replace_an_earlier_suggestion(
        self,
    ) -> None:
        text = "Ένας ψηλός κόκκινος αλεπού με γυαλιά."
        for words in (TEXT, text):
            describe(
                self.store,
                "red-fox",
                self.description(words),
                RecipeKind(self.parts),
                FakeModel([reply(PARTS)]).model(),
            )
        written = (self.store / "red-fox" / "suggestion.yml").read_text(encoding="utf-8")
        self.assertIn(f"text: {text}\n", written)
        self.assertNotIn(TEXT, written)

    def test_a_character_id_must_be_an_id(self) -> None:
        with self.assertRaises(CharacterError) as raised:
            describe(
                self.store,
                "Red Fox",
                self.description(),
                RecipeKind(self.parts),
                FakeModel([]).model(),
            )
        self.assertEqual(
            [str(problem) for problem in raised.exception.problems],
            [
                (
                    f"{self.store / 'Red Fox'}: is not a character id: lowercase letters and "
                    "digits joined by single hyphens"
                )
            ],
        )


class DescribeGenerationTest(Fixture):
    kind = GenerationKind(Frame(width=512, height=768), 4)

    def test_the_answer_becomes_a_brief_suggestion_with_the_owners_words(self) -> None:
        fake = FakeModel([reply(PROMPTS)])
        suggestion = describe(
            self.store, "red-fox", self.description(seed=3), self.kind, fake.model()
        )
        brief = Brief(
            name="Red Fox",
            voice=self.voice,
            description="a tall red fox in a green hoodie",
            style="flat vector cartoon",
            canvas=Frame(width=512, height=768),
            candidates=4,
            poses={"waving": "waves with the right paw"},
            text=TEXT,
        )
        self.assertEqual(
            suggestion,
            GenerationSuggestion(kind="generation", model=MODEL, seed=3, generation=brief),
        )
        self.assertEqual(self.suggested(), suggestion.model_dump())
        self.assertEqual(
            fake.asked,
            [
                (
                    [
                        {"role": "system", "content": PROMPTS_PROMPT + json.dumps(PROMPTS_SCHEMA)},
                        {"role": "user", "content": TEXT},
                    ],
                    PROMPTS_SCHEMA,
                    3,
                )
            ],
        )

    def test_the_prompts_schema_asks_for_a_description_a_style_and_poses(self) -> None:
        text = {"type": "string", "minLength": 1}
        pose = closed(
            {"name": {"type": "string", "pattern": "^[a-z0-9]+(-[a-z0-9]+)*$"}, "action": text}
        )
        self.assertEqual(
            PROMPTS_SCHEMA,
            closed({"description": text, "style": text, "poses": {"type": "array", "items": pose}}),
        )

    def test_prompts_that_do_not_fit_are_asked_again(self) -> None:
        wrong = reply({**PROMPTS, "poses": [{"name": "Waving", "action": " "}]})
        fake = FakeModel([wrong, reply(PROMPTS)])
        describe(self.store, "red-fox", self.description(), self.kind, fake.model())
        self.assertEqual(
            fake.asked[1][0][3]["content"].splitlines()[1:3],
            [
                (
                    "- poses[0].name: must be lowercase letters and digits joined by single "
                    "hyphens, such as intro-2"
                ),
                "- poses[0].action: must not be blank",
            ],
        )


class AcceptTest(Fixture):
    def test_an_accepted_recipe_is_written_and_builds(self) -> None:
        model = FakeModel([reply(PARTS)]).model()
        describe(self.store, "red-fox", self.description(), RecipeKind(self.parts), model)
        suggested = self.suggested()
        path = accept(self.store, "red-fox")
        self.assertEqual(path, self.store / "red-fox" / "recipe.yml")
        written = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertEqual(written, suggested["recipe"])
        self.assertFalse((self.store / "red-fox" / "suggestion.yml").exists())
        built = build(self.store, self.parts, "red-fox")
        self.assertEqual(built.definition.input["text"], TEXT)

    def test_an_accepted_brief_is_written_to_generation_yml(self) -> None:
        kind = GenerationKind(Frame(width=512, height=512), 2)
        model = FakeModel([reply(PROMPTS)]).model()
        describe(self.store, "red-fox", self.description(), kind, model)
        suggested = self.suggested()
        path = accept(self.store, "red-fox")
        self.assertEqual(path, self.store / "red-fox" / "generation.yml")
        written = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertEqual(written, suggested["generation"])
        self.assertFalse((self.store / "red-fox" / "suggestion.yml").exists())

    def test_a_suggestion_the_owner_stripped_of_its_text_is_written_without_one(self) -> None:
        kind = GenerationKind(Frame(width=512, height=512), 2)
        describe(
            self.store, "red-fox", self.description(), kind, FakeModel([reply(PROMPTS)]).model()
        )
        suggested = self.suggested()
        del suggested["generation"]["text"]
        path = self.store / "red-fox" / "suggestion.yml"
        path.write_text(yaml.safe_dump(suggested), encoding="utf-8")
        written = accept(self.store, "red-fox").read_text(encoding="utf-8")
        self.assertEqual(yaml.safe_load(written), suggested["generation"])
        self.assertNotIn("text", written)

    def test_a_missing_or_broken_suggestion_fails(self) -> None:
        path = self.store / "red-fox" / "suggestion.yml"
        with self.assertRaises(CharacterError) as raised:
            accept(self.store, "red-fox")
        self.assertEqual(
            [str(problem) for problem in raised.exception.problems],
            [f"{path}: is missing; run animonio character describe"],
        )
        path.parent.mkdir(parents=True)
        for text, problems in (
            (
                "kind: [",
                [f"{path}: line 1, column 8: expected the node content, but found '<stream end>'"],
            ),
            ("- recipe\n", [f"{path}: kind: must be recipe or generation"]),
            ("kind: portrait\n", [f"{path}: kind: must be recipe or generation"]),
            (
                "kind: recipe\nmodel: qwen3:4b\nseed: 1\n",
                [f"{path}: recipe: is required"],
            ),
        ):
            with self.subTest(text=text):
                path.write_text(text, encoding="utf-8")
                with self.assertRaises(CharacterError) as raised:
                    accept(self.store, "red-fox")
                self.assertEqual([str(problem) for problem in raised.exception.problems], problems)
                self.assertTrue(path.is_file())


class OllamaTest(unittest.TestCase):
    def test_the_model_asks_the_ollama_service_of_the_engines_file(self) -> None:
        body = json.dumps({"message": {"content": "{}"}}).encode()
        with FakeEngine(always(Reply(200, body))) as fake:
            engine = Assistant(url=fake.url, model=MODEL, timeout=5.0, retries=3)
            model = ollama(engine)
            messages = [{"role": "user", "content": "hi"}]
            self.assertEqual(model.ask(messages, PROMPTS_SCHEMA, 5), "{}")
        self.assertEqual((model.name, model.retries), (MODEL, 3))
        sent = fake.requests[0][1]
        self.assertEqual(
            (sent["messages"], sent["format"], sent["options"]),
            (messages, PROMPTS_SCHEMA, {"temperature": 0, "seed": 5}),
        )
