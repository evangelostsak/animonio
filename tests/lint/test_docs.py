import json
import re
import unittest
from functools import cache
from pathlib import Path

import yaml
from pydantic import BaseModel
from pydantic.fields import FieldInfo

from animonio.character.figure import definition as figure
from animonio.character.figure.action import definition as action
from animonio.character.figure.action.files import action_problems, shelved
from animonio.character.figure.contract import (
    FOUR_LEGGED,
    SHAPES,
    SKELETONS,
    TWO_LEGGED,
    Kind,
    Skeleton,
    Span,
)
from animonio.environment import definition as environment
from animonio.generation.puppet import brief as puppet
from animonio.maintenance import workspace
from animonio.spec import character, checks, engines, generation, models, recipe, workflow
from animonio.stages.compose.acting.lively import definition as lively
from animonio.stages.compose.acting.lively import files
from tests.repository import ROOT, files_with_suffix, relative

LINK = re.compile(r"\[(?P<text>[^\]]*)\]\((?P<target>[^)\s]+)\)")
HEADING = re.compile(r"^#{1,6}\s+(?P<title>.+?)\s*$", re.MULTILINE)
FENCE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
INLINE_CODE = re.compile(r"`[^`\n]+`")
EXTERNAL = ("http://", "https://", "mailto:")
PROJECT_FORMAT = ROOT / "docs" / "reference" / "project-format.md"
CHARACTER_FORMAT = ROOT / "docs" / "reference" / "character-format.md"
SPEECH = ROOT / "docs" / "reference" / "speech.md"
WORKFLOWS = ROOT / "workflows" / "README.md"
ACTIONS = ROOT / "docs" / "guides" / "writing-actions.md"
ENVIRONMENTS = ROOT / "docs" / "guides" / "building-environments.md"
SITUATIONS = ROOT / "docs" / "guides" / "writing-situations.md"
WORKSPACES = ROOT / "docs" / "guides" / "workspaces.md"
LIBRARY = files.Library(None)
SECTION = re.compile(r"^#{2,3} (.+)$", re.MULTILINE)
ROW = re.compile(
    r"^\| `(?P<field>\w+)` \| [^|]+ \| (?P<default>[^|]+) \| (?P<description>[^|]+) \|$",
    re.MULTILINE,
)
TABLES: dict[Path, dict[str, type[BaseModel]]] = {
    PROJECT_FORMAT: {
        "Project": models.Project,
        "Format": models.Format,
        "Loudness": models.Loudness,
        "Voices": models.Voice,
        "People": models.Person,
        "Speech": models.Speech,
        "Timeline": models.Timeline,
        "Characters": models.Character,
        "Music": models.Music,
        "Alignment": models.Alignment,
        "Captions": models.Captions,
        "Verification": models.Verification,
        "Scenes": models.Scene,
        "Ambience": models.Ambience,
        "Footsteps": models.Footsteps,
        "Sounds": models.Sound,
        "Shots": models.Shot,
        "Situations": models.Setting,
        "Lines": models.Line,
        "Recordings": models.Recording,
        "Common Element Fields": models.Placement,
        "Character Elements": models.CharacterElement,
        "Acts": models.Act,
        "Following": models.Follow,
        "Places": models.Place,
        "Spots": models.Spot,
        "Turns": models.Turn,
        "Image Elements": models.ImageElement,
        "Video Elements": models.VideoElement,
        "Text Elements": models.TextElement,
        "Clips": models.Clip,
    },
    CHARACTER_FORMAT: {
        "Character": character.Definition,
        "Canvas": character.Canvas,
        "Anchors": character.Anchors,
        "Points": character.Point,
        "Provenance": character.Provenance,
        "Model Versions": character.ModelVersion,
        "Layer Provenance": character.Made,
        "Manifest": character.Manifest,
        "Model Source": character.ModelSource,
        "Recipe": recipe.Recipe,
        "Hair": recipe.Hair,
        "Outfit Parts": recipe.Garment,
        "Style": recipe.Style,
        "Colours": recipe.Colours,
        "Generation": generation.Brief,
        "Generation Canvas": generation.Frame,
        "Draft": generation.Draft,
        "Candidates": generation.Candidate,
        "Regions": generation.Regions,
        "Boxes": generation.Box,
        "Recipe Suggestion": recipe.RecipeSuggestion,
        "Generation Suggestion": generation.GenerationSuggestion,
        "Puppet Brief": puppet.Brief,
        "3D Character": figure.Definition,
        "Expressions": figure.Expression,
        "Hand Shapes": figure.Hand,
        "Things to Hold": figure.Prop,
        "Character Sounds": figure.Sound,
        "Outfits File": figure.Wardrobe,
        "Outfits": figure.Outfit,
        "Accessories": figure.Accessory,
    },
    SPEECH: {
        "Engines": engines.Engines,
        "Engine": engines.Engine,
        "Transcription": engines.Transcription,
        "Generation": engines.Generation,
        "Assistant": engines.Assistant,
    },
    WORKFLOWS: {
        "Workflow": workflow.Declaration,
        "Targets": workflow.Target,
        "Inputs": workflow.Input,
        "Outputs": workflow.Output,
    },
    ACTIONS: {
        "Action": action.Action,
        "Pose": action.Pose,
        "Shift": action.Shift,
        "Angles": action.Angles,
        "Contact": action.Contact,
    },
    ENVIRONMENTS: {
        "Environment": environment.Environment,
        "Edges": environment.Edges,
        "Ground": environment.Ground,
        "Backdrop": environment.Backdrop,
        "Light": environment.Light,
        "Places": environment.Spot,
        "Things": environment.Thing,
        "Records": environment.Making,
        "Generated Records": environment.Generated,
        "Manifest": environment.Manifest,
    },
    SITUATIONS: {
        "Situation": lively.Situation,
        "Posture": lively.Posture,
        "Gait": lively.Gait,
        "Glances": lively.Glances,
        "Movements": lively.Movements,
        "Following": lively.Following,
    },
    WORKSPACES: {
        "Workspace File": workspace.Layout,
    },
}
KINDS: dict[Kind, str] = {TWO_LEGGED: "On Two Legs", FOUR_LEGGED: "On Four Legs"}
ELEMENTS = (
    models.CharacterElement,
    models.ImageElement,
    models.VideoElement,
    models.TextElement,
)


def markdown_files() -> tuple[Path, ...]:
    return files_with_suffix(".md")


def prose(path: Path) -> str:
    return INLINE_CODE.sub("", FENCE.sub("", path.read_text(encoding="utf-8")))


def slug(title: str) -> str:
    return re.sub(r"[^\w\- ]", "", title.strip().lower()).replace(" ", "-")


@cache
def anchors(path: Path) -> frozenset[str]:
    text = FENCE.sub("", path.read_text(encoding="utf-8"))
    return frozenset(slug(title) for title in HEADING.findall(text))


def reference_sections(reference: Path) -> dict[str, str]:
    parts = SECTION.split(reference.read_text(encoding="utf-8"))
    return {
        re.sub(r"[^\w ]", "", title).strip(): body
        for title, body in zip(parts[1::2], parts[2::2], strict=True)
    }


def example(reference: Path, heading: str, language: str = "yaml") -> object:
    pattern = rf"^## {heading}.*?^```{language}\n(?P<yaml>.*?)^```"
    match = re.search(pattern, reference.read_text(encoding="utf-8"), re.MULTILINE | re.DOTALL)
    if match is None:
        message = f"{relative(reference)} has no {language} block under its {heading} heading"
        raise AssertionError(message)
    return yaml.safe_load(match["yaml"])


def limits(span: Span) -> str:
    return "-" if span == (0, 0) else f"{span[0]} to {span[1]}"


def bone_rows(skeleton: Skeleton) -> list[str]:
    limbs, rows = skeleton.limbs, []
    for name, bone in (skeleton.trunk | limbs).items():
        side = "<side>" if name in limbs else ""
        parent = f"<side>{bone.parent}" if bone.parent in limbs else bone.parent
        hangs = "-" if parent is None else f"`{parent}`"
        spans = (limits(span) for span in (bone.x, bone.y, bone.z, bone.twist))
        rows.append(f"| `{side}{name}` | {hangs} | {' | '.join(spans)} |")
    return rows


def unset_fields(document: BaseModel, tables: dict[str, type[BaseModel]]) -> list[tuple[str, str]]:
    every_field = {
        (model.__name__, name)
        for model in tables.values()
        if model is not models.Placement
        for name in model.model_fields
    }
    return sorted(every_field - fields_set(document))


def subclasses(model: type[BaseModel]) -> set[type[BaseModel]]:
    found = set(model.__subclasses__())
    for child in model.__subclasses__():
        found |= subclasses(child)
    return found


def documented_fields(model: type[BaseModel]) -> dict[str, FieldInfo]:
    inherited = models.Placement.model_fields if model in ELEMENTS else {}
    return {
        name: field
        for name, field in model.model_fields.items()
        if name not in inherited or field.description != inherited[name].description
    }


def documented_default(field: FieldInfo) -> str:
    if field.is_required():
        return "required"
    if isinstance(field.default, BaseModel):
        return "all defaults"
    return f"`{json.dumps(field.default)}`"


def fields_set(model: BaseModel) -> set[tuple[str, str]]:
    found = {(type(model).__name__, name) for name in model.model_fields_set}
    for name in model.model_fields_set:
        value = getattr(model, name)
        items = value.values() if isinstance(value, dict) else value
        for item in items if isinstance(value, dict | list) else [value]:
            if isinstance(item, BaseModel):
                found |= fields_set(item)
    return found


class DocsStructureTest(unittest.TestCase):
    def test_every_docs_directory_has_a_readme(self) -> None:
        directories = {path.parent for path in markdown_files() if ROOT / "docs" in path.parents}
        missing = sorted(
            relative(directory)
            for directory in directories
            if not (directory / "README.md").is_file()
        )
        self.assertEqual(missing, [])


class MarkdownTest(unittest.TestCase):
    def test_no_em_dash_in_markdown(self) -> None:
        offenders = [relative(path) for path in markdown_files() if "—" in prose(path)]
        self.assertEqual(offenders, [])

    def test_relative_links_point_to_existing_files(self) -> None:
        broken = []
        for path in markdown_files():
            for match in LINK.finditer(prose(path)):
                target = match.group("target")
                file_part = target.partition("#")[0]
                if target.startswith(EXTERNAL) or not file_part:
                    continue
                if not (path.parent / file_part).resolve().exists():
                    broken.append(f"{relative(path)}: {target}")
        self.assertEqual(broken, [])

    def test_anchors_point_to_existing_headings(self) -> None:
        broken = []
        for path in markdown_files():
            for match in LINK.finditer(prose(path)):
                target = match.group("target")
                file_part, _, anchor = target.partition("#")
                if target.startswith(EXTERNAL) or not anchor:
                    continue
                destination = (path.parent / file_part).resolve() if file_part else path
                if destination.suffix == ".md" and anchor not in anchors(destination):
                    broken.append(f"{relative(path)}: {target}")
        self.assertEqual(broken, [])

    def test_full_urls_are_never_link_text(self) -> None:
        offenders = [
            f"{relative(path)}: {match.group('text')}"
            for path in markdown_files()
            for match in LINK.finditer(prose(path))
            if match.group("text").startswith(EXTERNAL)
        ]
        self.assertEqual(offenders, [])


class FormatReferenceTest(unittest.TestCase):
    def test_every_format_model_has_a_table(self) -> None:
        documented = {model for tables in TABLES.values() for model in tables.values()}
        self.assertEqual(documented, subclasses(models.Strict))
        for reference, tables in TABLES.items():
            with self.subTest(reference=relative(reference)):
                self.assertLessEqual(set(tables), set(reference_sections(reference)))

    def test_every_field_is_listed_with_its_default_and_description(self) -> None:
        for reference, tables in TABLES.items():
            sections = reference_sections(reference)
            for title, model in tables.items():
                with self.subTest(reference=relative(reference), section=title):
                    rows = [
                        (row["field"], row["default"].strip(), row["description"].strip())
                        for row in ROW.finditer(sections[title])
                    ]
                    expected = [
                        (name, documented_default(field), field.description)
                        for name, field in documented_fields(model).items()
                    ]
                    self.assertEqual(rows, expected)

    def test_the_project_example_is_a_valid_project_that_sets_every_field(self) -> None:
        project = models.Project.model_validate(example(PROJECT_FORMAT, "Example"))
        self.assertEqual(checks.references(project) + checks.duplicates(project), [])
        self.assertEqual(unset_fields(project, TABLES[PROJECT_FORMAT]), [])

    def test_the_character_example_is_a_valid_definition_that_sets_every_field(self) -> None:
        definition = character.Definition.model_validate(example(CHARACTER_FORMAT, "Example"))
        tables = {
            title: model
            for title, model in TABLES[CHARACTER_FORMAT].items()
            if model.__module__ == character.__name__
            and model not in {character.Manifest, character.ModelSource}
        }
        self.assertEqual(unset_fields(definition, tables), [])

    def test_the_3d_and_outfits_examples_are_valid_and_set_every_field(self) -> None:
        tables = TABLES[CHARACTER_FORMAT]
        dummy = figure.Definition.model_validate(example(CHARACTER_FORMAT, "3D Example"))
        parts = ("Expressions", "Hand Shapes", "Things to Hold", "Character Sounds")
        described = {title: tables[title] for title in ("3D Character", *parts)}
        self.assertEqual(unset_fields(dummy, described), [])
        document = example(CHARACTER_FORMAT, "Outfits Example", "json")
        wardrobe = figure.Wardrobe.model_validate(document)
        worn = {title: tables[title] for title in ("Outfits File", "Outfits", "Accessories")}
        self.assertEqual(unset_fields(wardrobe, worn), [])
        committed = ROOT / "characters" / "dummy" / "model" / "outfits.json"
        self.assertEqual(document, json.loads(committed.read_text(encoding="utf-8")))

    def test_the_environment_example_is_valid(self) -> None:
        made = environment.Environment.model_validate(example(ENVIRONMENTS, "Environment"))
        self.assertTrue(made.places and made.things)

    def test_the_bones_and_shape_keys_are_the_ones_of_the_contract(self) -> None:
        sections = reference_sections(CHARACTER_FORMAT)
        for kind, title in ((TWO_LEGGED, "Bones"), (FOUR_LEGGED, "Four Legs")):
            with self.subTest(skeleton=kind):
                rows = [row for row in sections[title].splitlines() if row.startswith("| `")]
                self.assertEqual(rows, bone_rows(SKELETONS[kind]))
        listed = re.findall(r"`(\w+/\w+)`", sections["Shape Keys"])
        self.assertEqual(sorted(listed), sorted(SHAPES))
        four = SKELETONS[FOUR_LEGGED]
        more = [name for name in four.shapes if name not in SHAPES]
        for name in (*more, *four.empties, *four.calls):
            self.assertIn(f"`{name}`", sections["Four Legs"])

    def test_the_engines_example_is_a_valid_engines_file_that_sets_every_field(self) -> None:
        document = engines.Engines.model_validate(example(SPEECH, "Example"))
        self.assertEqual(unset_fields(document, TABLES[SPEECH]), [])

    def test_the_engines_file_of_the_examples_has_every_voice_of_their_projects(self) -> None:
        document = yaml.safe_load((ROOT / "examples" / "engines.yml").read_text(encoding="utf-8"))
        served = {
            (name, model)
            for name, engine in engines.Engines.model_validate(document).engines.items()
            for model in engine.models
        }
        spoken = {
            (voice["engine"], voice["model"])
            for path in (ROOT / "examples").glob("*/project.yml")
            for voice in yaml.safe_load(path.read_text(encoding="utf-8"))["voices"].values()
        }
        self.assertTrue(spoken)
        self.assertEqual(spoken - served, set())

    def test_the_recipe_and_style_examples_are_valid_and_set_every_field(self) -> None:
        drawn = recipe.Recipe.model_validate(example(CHARACTER_FORMAT, "Recipe Example"))
        style = recipe.Style.model_validate(example(CHARACTER_FORMAT, "Style Example"))
        tables = TABLES[CHARACTER_FORMAT]
        self.assertEqual(
            unset_fields(
                drawn, {title: tables[title] for title in ("Recipe", "Hair", "Outfit Parts")}
            ),
            [],
        )
        self.assertEqual(
            unset_fields(style, {title: tables[title] for title in ("Style", "Colours")}), []
        )

    def test_the_generation_and_draft_examples_are_valid_and_set_every_field(self) -> None:
        tables = TABLES[CHARACTER_FORMAT]
        brief = generation.Brief.model_validate(example(CHARACTER_FORMAT, "Generation Example"))
        self.assertEqual(
            unset_fields(
                brief, {title: tables[title] for title in ("Generation", "Generation Canvas")}
            ),
            [],
        )
        draft = generation.Draft.model_validate(example(CHARACTER_FORMAT, "Draft"))
        self.assertEqual(
            unset_fields(
                draft,
                {title: tables[title] for title in ("Draft", "Candidates", "Regions", "Boxes")},
            ),
            [],
        )

    def test_the_puppet_example_is_a_valid_brief_that_sets_every_field(self) -> None:
        parsed = puppet.Brief.model_validate(example(CHARACTER_FORMAT, "Puppet Example"))
        tables = TABLES[CHARACTER_FORMAT]
        self.assertEqual(unset_fields(parsed, {"Puppet Brief": tables["Puppet Brief"]}), [])

    def test_the_suggestion_example_is_a_valid_recipe_suggestion_that_sets_every_field(
        self,
    ) -> None:
        suggestion = recipe.RecipeSuggestion.model_validate(
            example(CHARACTER_FORMAT, "Suggestion Example")
        )
        tables = TABLES[CHARACTER_FORMAT]
        titles = ("Recipe Suggestion", "Recipe", "Hair", "Outfit Parts")
        self.assertEqual(unset_fields(suggestion, {title: tables[title] for title in titles}), [])

    def test_the_workflow_example_is_a_committed_declaration_that_sets_every_field(self) -> None:
        document = example(WORKFLOWS, "Example")
        declared = workflow.Declaration.model_validate(document)
        self.assertEqual(unset_fields(declared, TABLES[WORKFLOWS]), [])
        committed = yaml.safe_load((ROOT / "workflows" / "text-to-image.yml").read_text())
        self.assertEqual(document, committed)

    def test_the_action_example_is_a_valid_action_that_sets_every_field(self) -> None:
        shown = action.Action.model_validate(example(ACTIONS, "Example"))
        self.assertEqual(action_problems(shown), [])
        self.assertEqual(unset_fields(shown, TABLES[ACTIONS]), [])

    def test_the_guide_lists_every_action_of_the_library_with_its_length_and_speed(self) -> None:
        sections = reference_sections(ACTIONS)
        for kind, title in KINDS.items():
            expected = {
                name: ("in a loop" if found.loop else "once", found.length, found.speed)
                for name in LIBRARY.actions.files[kind]
                for found in [shelved(LIBRARY.actions, name, kind)]
            }
            listed = {
                name: (plays, float(seconds), float(speed))
                for name, plays, seconds, speed in re.findall(
                    r"^\| `([\w-]+)` \| ([^|]+) \| ([\d.]+) \| ([\d.]+) \|",
                    sections[title],
                    re.MULTILINE,
                )
            }
            with self.subTest(skeleton=kind):
                self.assertEqual(listed, expected)

    def test_the_situation_example_is_a_valid_situation_that_sets_every_field(self) -> None:
        shown = lively.Situation.model_validate(example(SITUATIONS, "Example"))
        self.assertEqual(files.problems(shown, TWO_LEGGED, LIBRARY), [])
        self.assertEqual(unset_fields(shown, TABLES[SITUATIONS]), [])

    def test_the_guide_lists_every_situation_with_its_small_movements(self) -> None:
        sections = reference_sections(SITUATIONS)
        for kind, title in KINDS.items():
            rows = [
                re.findall(r"`([\w-]+)`", row)
                for row in sections[title].splitlines()
                if row.startswith("| `")
            ]
            listed = {name: named for name, *named in rows}
            for name in LIBRARY.situations.files[kind]:
                with self.subTest(skeleton=kind, situation=name):
                    kinds = files.situation(LIBRARY, kind, name).movements.kinds
                    self.assertEqual(listed.pop(name)[-len(kinds) :], list(kinds))
            self.assertEqual(listed.keys(), LIBRARY.movements.files[kind].keys())

    def test_the_guide_lists_every_small_movement_with_its_length(self) -> None:
        sections = reference_sections(SITUATIONS)
        for kind, title in KINDS.items():
            rows = re.findall(r"^\| `([\w-]+)` \| ([\d.]+) \|", sections[title], re.MULTILINE)
            expected = {
                name: files.movement(name, kind, LIBRARY).length
                for name in LIBRARY.movements.files[kind]
            }
            with self.subTest(skeleton=kind):
                self.assertEqual({name: float(seconds) for name, seconds in rows}, expected)

    def test_the_manifest_example_is_a_valid_manifest(self) -> None:
        manifest = character.Manifest.model_validate(example(CHARACTER_FORMAT, "Frozen Versions"))
        self.assertEqual(manifest.version, 1)
