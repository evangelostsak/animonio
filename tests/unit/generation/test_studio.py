import base64
import hashlib
import shutil
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

import yaml
from PIL import Image

from animonio.character.errors import CharacterError
from animonio.generation import cutout, prompts, studio
from animonio.generation.client import GenerationError, Progress, Started
from animonio.generation.studio import Studio, candidates, pick, variants
from animonio.generation.workflow import WorkflowError, load_workflow
from animonio.spec.character import Definition, Made, ModelVersion
from animonio.spec.engines import Generation
from animonio.spec.generation import Box, Brief, Draft, Regions
from tests.repository import ROOT
from tests.unit.generation.fakes import (
    PROMPT_ID,
    FakeComfyUI,
    Reply,
    event,
    history,
    image,
    succeeded,
)
from tests.unit.generation.painter import DARK, SKIN, Painter, character, cut_out, png
from tests.unit.spec.test_generation import brief

WORKFLOWS = ROOT / "workflows"
LAYERS = [
    "body",
    "eyes-closed",
    "eyes-open",
    "head",
    *(f"mouth/{shape}" for shape in "abcdef"),
]
SIZE = (256, 384)
REGIONS = Regions(
    eyes=Box(left=88, top=80, right=168, bottom=120),
    mouth=Box(left=96, top=120, right=160, bottom=176),
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rgb(image: Image.Image, at: tuple[int, int]) -> tuple[int, ...]:
    return cast("tuple[int, ...]", image.getpixel(at))[:3]


def bounds(layer: Image.Image) -> tuple[int, int, int, int]:
    return cast("tuple[int, int, int, int]", layer.getchannel("A").getbbox())


class StudioCase(unittest.TestCase):
    store: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.store = Path(workspace.name) / "characters"
        self.directory = self.store / "max"
        self.directory.mkdir(parents=True)
        self.write_brief()
        self.painter = Painter(shift=(3, -2))
        self.studio = Studio(WORKFLOWS, self.painter)

    def write_brief(self, **fields: Any) -> None:
        text = yaml.safe_dump(brief(**fields), sort_keys=False)
        (self.directory / "generation.yml").write_text(text, encoding="utf-8")

    def draft(self) -> Draft:
        return Draft.model_validate(yaml.safe_load((self.directory / "draft.yml").read_text()))

    def definition(self) -> Definition:
        text = (self.directory / "character.yml").read_text(encoding="utf-8")
        return Definition.model_validate(yaml.safe_load(text))

    def problems(self, error: CharacterError) -> list[str]:
        return [str(problem) for problem in error.problems]

    def layer(self, name: str) -> Image.Image:
        with Image.open(self.directory / "layers" / f"{name}.png") as layer:
            return layer.convert("RGBA")

    def picked(self, number: int = 2) -> None:
        candidates(self.store, "max", 7, self.studio)
        pick(self.store, "max", number)
        self.painter.calls.clear()


class CandidatesTest(StudioCase):
    def test_every_candidate_is_drawn_with_the_next_seed_and_recorded_in_the_draft(self) -> None:
        paths = candidates(self.store, "max", 7, self.studio)
        folder = self.directory / "candidates"
        self.assertEqual(paths, [folder / "1.png", folder / "2.png"])
        self.assertEqual(
            [path.read_bytes() for path in paths], [png(character(SIZE, seed)) for seed in (7, 8)]
        )
        prompt = prompts.candidate(Brief.model_validate(brief()))
        self.assertEqual(
            self.painter.calls,
            [
                ("text-to-image", {"prompt": prompt, "width": "256", "height": "384"}, seed)
                for seed in (7, 8)
            ],
        )
        self.assertEqual(
            self.draft().model_dump(),
            {
                "candidates": [
                    {"seed": seed, "workflow": "text-to-image", "prompt": prompt} for seed in (7, 8)
                ],
                "base": None,
                "regions": None,
            },
        )

    def test_the_review_sheet_shows_every_candidate_with_its_number_and_seed(self) -> None:
        self.write_brief(candidates=5)
        paths = candidates(self.store, "max", 40, self.studio)
        sheet = (self.directory / "candidates" / "sheet.svg").read_text(encoding="utf-8")
        lines = sheet.splitlines()
        self.assertEqual(
            lines[0], '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1104 892">'
        )
        self.assertEqual(lines[1], '<rect width="1104" height="892" fill="#ffffff"/>')
        self.assertEqual(lines[-1], "</svg>")
        self.assertTrue(sheet.endswith("</svg>\n"))
        groups = [line for line in lines if line.startswith("<g ")]
        self.assertEqual(
            groups,
            [
                '<g transform="translate(16 16)">',
                '<g transform="translate(288 16)">',
                '<g transform="translate(560 16)">',
                '<g transform="translate(832 16)">',
                '<g transform="translate(16 454)">',
            ],
        )
        self.assertEqual(lines.count("</g>"), 5)
        images = [line for line in lines if line.startswith("<image ")]
        self.assertEqual(
            images,
            [
                '<image width="256" height="384" href="data:image/png;base64,'
                f'{base64.b64encode(path.read_bytes()).decode()}"/>'
                for path in paths
            ],
        )
        labels = [line for line in lines if line.startswith("<text ")]
        self.assertEqual(
            labels[4],
            '<text x="128" y="412" font-family="sans-serif" font-size="19" '
            'text-anchor="middle">candidate 5, seed 44</text>',
        )

    def test_references_choose_the_workflow_for_their_count_and_are_passed_by_path(self) -> None:
        for count in (1, 2, 3):
            with self.subTest(count=count):
                names = [f"references/sketch-{index}.png" for index in range(count)]
                for name in names:
                    (self.directory / name).parent.mkdir(exist_ok=True)
                    (self.directory / name).write_bytes(png(character((32, 32), 1)))
                self.write_brief(references=names, candidates=1)
                self.painter.calls.clear()
                candidates(self.store, "max", 3, self.studio)
                ((workflow, given, seed),) = self.painter.calls
                self.assertEqual((workflow, seed), (f"references-to-image/{count}", 3))
                self.assertEqual(
                    [given[f"reference-{index + 1}"] for index in range(count)],
                    [str(self.directory / name) for name in names],
                )
                self.assertTrue(given["prompt"].endswith("from the reference images."))
                self.assertEqual(self.draft().candidates[0].workflow, workflow)

    def test_a_missing_reference_is_named_before_anything_is_drawn(self) -> None:
        self.write_brief(references=["sketch.png", "photo.png"])
        (self.directory / "photo.png").write_bytes(b"photo")
        with self.assertRaises(CharacterError) as raised:
            candidates(self.store, "max", 7, self.studio)
        path = self.directory / "generation.yml"
        self.assertEqual(self.problems(raised.exception), [f"{path}: references[0]: is not a file"])
        self.assertEqual(self.painter.calls, [])

    def test_a_new_run_replaces_the_candidates_and_starts_a_new_draft(self) -> None:
        self.picked()
        stale = self.directory / "candidates" / "9.png"
        stale.write_bytes(b"stale")
        self.write_brief(candidates=1)
        candidates(self.store, "max", 20, self.studio)
        self.assertEqual(
            sorted(path.name for path in stale.parent.iterdir()), ["1.png", "sheet.svg"]
        )
        self.assertEqual(
            (len(self.draft().candidates), self.draft().base, self.draft().candidates[0].seed),
            (1, None, 20),
        )

    def test_a_failed_run_keeps_the_earlier_candidates_and_draft(self) -> None:
        self.picked()
        before = {
            path.name: path.read_bytes() for path in (self.directory / "candidates").iterdir()
        }
        drafted = (self.directory / "draft.yml").read_text()
        calls: list[int] = []

        def failing(_workflow: Any, _inputs: Any, seed: int) -> bytes:
            calls.append(seed)
            if len(calls) == 2:
                message = "node 9 failed"
                raise GenerationError(message)
            return png(character(SIZE, seed))

        with self.assertRaises(GenerationError):
            candidates(self.store, "max", 30, Studio(WORKFLOWS, failing))
        after = {path.name: path.read_bytes() for path in (self.directory / "candidates").iterdir()}
        self.assertEqual(after, before)
        self.assertEqual((self.directory / "draft.yml").read_text(), drafted)

    def test_an_image_of_the_wrong_size_or_no_image_fails_the_run(self) -> None:
        def small(_workflow: Any, _inputs: Any, seed: int) -> bytes:
            return png(character((64, 32), seed))

        with self.assertRaises(GenerationError) as raised:
            candidates(self.store, "max", 7, Studio(WORKFLOWS, small))
        self.assertEqual(
            str(raised.exception), "text-to-image made a 64x32 image, but the canvas is 256x384"
        )

        def junk(_workflow: Any, _inputs: Any, _seed: int) -> bytes:
            return b"junk"

        with self.assertRaises(GenerationError) as raised:
            candidates(self.store, "max", 7, Studio(WORKFLOWS, junk))
        self.assertEqual(
            str(raised.exception), "text-to-image made an image that is not a readable image"
        )
        self.assertFalse((self.directory / "draft.yml").exists())

    def test_a_workflow_needs_an_output_named_image(self) -> None:
        folder = self.store.parent / "workflows"
        shutil.copytree(WORKFLOWS, folder)
        declaration = folder / "text-to-image.yml"
        document = yaml.safe_load(declaration.read_text())
        document["outputs"] = {"picture": document["outputs"]["image"]}
        declaration.write_text(yaml.safe_dump(document), encoding="utf-8")
        with self.assertRaises(WorkflowError) as raised:
            candidates(self.store, "max", 7, Studio(folder, self.painter))
        self.assertEqual(str(raised.exception), f"{declaration}: needs an output named image")

    def test_a_bad_id_or_brief_is_reported_with_its_path(self) -> None:
        with self.assertRaises(CharacterError) as raised:
            candidates(self.store, "Max", 7, self.studio)
        self.assertEqual(
            self.problems(raised.exception),
            [
                (
                    f"{self.store / 'Max'}: is not a character id: lowercase letters and digits "
                    "joined by single hyphens"
                )
            ],
        )
        (self.directory / "generation.yml").write_text("name: Max\n", encoding="utf-8")
        with self.assertRaises(CharacterError) as raised:
            candidates(self.store, "max", 7, self.studio)
        self.assertEqual(
            self.problems(raised.exception)[0],
            f"{self.directory / 'generation.yml'}: voice: is required",
        )
        (self.directory / "generation.yml").unlink()
        with self.assertRaises(CharacterError) as raised:
            candidates(self.store, "max", 7, self.studio)
        self.assertEqual(
            self.problems(raised.exception),
            [f"{self.directory / 'generation.yml'}: cannot be read: No such file or directory"],
        )


class PickTest(StudioCase):
    def test_a_pick_names_the_base_and_forgets_the_regions(self) -> None:
        candidates(self.store, "max", 7, self.studio)
        path = self.directory / "draft.yml"
        drafted = self.draft().model_copy(update={"regions": REGIONS})
        studio.save(path, drafted)
        chosen = pick(self.store, "max", 2)
        self.assertEqual(chosen.seed, 8)
        self.assertEqual((self.draft().base, self.draft().regions), (2, None))
        self.assertEqual(self.draft().candidates, drafted.candidates)

    def test_only_a_drawn_candidate_can_be_picked(self) -> None:
        candidates(self.store, "max", 7, self.studio)
        path = self.directory / "draft.yml"
        for number in (0, 3):
            with self.subTest(number=number), self.assertRaises(CharacterError) as raised:
                pick(self.store, "max", number)
            self.assertEqual(
                self.problems(raised.exception),
                [f"{path}: candidate {number} is not in the draft, which holds candidates 1 to 2"],
            )
        self.assertIsNone(self.draft().base)
        pick(self.store, "max", 1)
        self.assertEqual(self.draft().base, 1)

    def test_a_pick_needs_a_draft(self) -> None:
        with self.assertRaises(CharacterError) as raised:
            pick(self.store, "max", 1)
        self.assertEqual(
            self.problems(raised.exception),
            [f"{self.directory / 'draft.yml'}: is missing; run animonio character generate"],
        )
        with self.assertRaises(CharacterError):
            pick(self.store, "Max", 1)


class VariantsTest(StudioCase):
    def test_every_layer_is_made_from_the_base_and_the_character_is_written(self) -> None:
        self.write_brief(mouths=["x", "g", "x"], poses={"wave": "raises the right paw and waves"})
        self.picked()
        made = variants(self.store, "max", 11, [], self.studio)
        names = [*LAYERS, "mouth/g", "mouth/x", "poses/wave"]
        self.assertEqual(sorted(made.layers), sorted(names))
        base = self.directory / "candidates" / "2.png"
        planned = [
            ("eyes-closed", prompts.EYES),
            *((f"mouth/{shape}", prompts.mouth(shape)) for shape in "abcdefxg"),
            ("poses/wave", prompts.pose("raises the right paw and waves")),
        ]
        expected = []
        for name, instruction in planned:
            raw = self.directory / "variants" / f"{name.replace('/', '-')}.png"
            expected += [
                ("edit-in-place", {"instruction": instruction, "image": str(base)}, 11),
                ("remove-background", {"image": str(raw)}, 11),
            ]
        expected.append(("remove-background", {"image": str(base)}, 11))
        self.assertEqual(self.painter.calls, expected)
        self.assertEqual(self.draft().regions, REGIONS)
        written = self.definition()
        self.assertEqual(written.kind, "generated")
        self.assertEqual(written.layer_format, "png")
        self.assertEqual((written.canvas.width, written.canvas.height), SIZE)
        self.assertEqual(
            written.input,
            {
                "description": "A cheerful fox in a green hoodie",
                "style": "flat cartoon with thick outlines",
                "references": [],
                "canvas": {"width": 256, "height": 384},
                "candidates": 2,
                "mouths": ["x", "g", "x"],
                "poses": {"wave": "raises the right paw and waves"},
            },
        )
        self.assertEqual(
            (written.anchors.eyes.x, written.anchors.eyes.y, written.anchors.mouth.y),
            (128.0, 100.0, 148.0),
        )
        self.assertEqual(
            (written.anchors.head_pivot.x, written.anchors.head_pivot.y), (128.0, 196.0)
        )

    def test_the_provenance_records_every_model_workflow_prompt_and_seed(self) -> None:
        self.picked()
        variants(self.store, "max", 11, [], self.studio)
        provenance = self.definition().provenance
        base = Made(workflow="text-to-image", prompt=self.draft().candidates[1].prompt, seed=8)
        self.assertEqual(provenance.layers["body"], base)
        self.assertEqual(provenance.layers["eyes-open"], base)
        self.assertNotIn("head", provenance.layers)
        self.assertEqual(
            provenance.layers["mouth/d"],
            Made(workflow="edit-in-place", prompt=prompts.mouth("d"), seed=11),
        )
        self.assertEqual(list(provenance.layers), sorted(provenance.layers))
        self.assertEqual(provenance.seeds, [8, 11])
        self.assertEqual(
            provenance.workflows,
            {
                name: sha256(WORKFLOWS / f"{name}.json")
                for name in ("edit-in-place", "remove-background", "text-to-image")
            },
        )
        models = {
            (file, sha)
            for name in ("edit-in-place", "remove-background", "text-to-image")
            for file, sha in load_workflow(WORKFLOWS / f"{name}.yml").declaration.models.items()
        }
        self.assertEqual(
            provenance.models,
            [ModelVersion(name=file, version=sha) for file, sha in sorted(models)],
        )
        self.assertEqual(len(provenance.models), 4)

    def test_the_layers_line_up_with_the_base_and_differ_only_in_their_regions(self) -> None:
        self.write_brief(poses={"wave": "waves"})
        self.picked()
        variants(self.store, "max", 11, [], self.studio)
        body = self.layer("body")
        self.assertEqual(body.tobytes(), cutout.cleared(cut_out(character(SIZE, 8))).tobytes())
        self.assertEqual(body.getpixel((0, 0)), (0, 0, 0, 0))
        self.assertIsNone(self.layer("head").getbbox())
        blink = Image.alpha_composite(body, self.layer("eyes-closed"))
        self.assertEqual(rgb(body, (110, 100)), DARK)
        self.assertEqual(rgb(blink, (110, 100)), SKIN)
        self.assertEqual(rgb(blink, (110, 104)), DARK)
        for name in ("eyes-closed", "eyes-open"):
            with self.subTest(layer=name):
                left, top, right, bottom = bounds(self.layer(name))
                region = REGIONS.eyes
                self.assertGreaterEqual((left, top), (region.left - 10, region.top - 10))
                self.assertLessEqual((right, bottom), (region.right + 10, region.bottom + 10))
        opened = Image.alpha_composite(body, self.layer("eyes-open"))
        self.assertEqual(opened.tobytes(), body.tobytes())
        wide = Image.alpha_composite(body, self.layer("mouth/d"))
        self.assertEqual(rgb(wide, (128, 150)), (150, 40, 40))
        self.assertEqual(rgb(body, (128, 150)), SKIN)
        with Image.open(self.directory / "variants" / "mouth-d.png") as edit:
            self.assertEqual(rgb(edit.convert("RGBA"), (110, 99)), (255, 255, 255))
        self.assertEqual(rgb(wide, (107, 101)), DARK)
        pose = self.layer("poses/wave")
        self.assertEqual(rgb(pose, (165, 150)), SKIN)
        self.assertEqual(pose.getpixel((10, 10)), (0, 0, 0, 0))
        face = (90, 85, 155, 125)
        self.assertEqual(pose.crop(face).tobytes(), body.crop(face).tobytes())
        self.assertNotEqual(
            pose.crop((0, 300, 256, 384)).tobytes(), body.crop((0, 300, 256, 384)).tobytes()
        )

    def test_one_variant_is_made_again_and_every_other_layer_stays_the_same(self) -> None:
        self.picked()
        variants(self.store, "max", 11, [], self.studio)
        before = {path: path.read_bytes() for path in (self.directory / "layers").rglob("*.png")}
        self.painter.calls.clear()
        self.painter.shift = (-4, 3)
        made = variants(self.store, "max", 99, ["mouth/d", "mouth/d"], self.studio)
        self.assertEqual(
            [(name, seed) for name, _, seed in self.painter.calls],
            [("edit-in-place", 99), ("remove-background", 99)],
        )
        after = {path: path.read_bytes() for path in (self.directory / "layers").rglob("*.png")}
        self.assertEqual(set(after), set(before))
        changed = [
            path.relative_to(self.directory).as_posix()
            for path in after
            if after[path] != before[path]
        ]
        self.assertEqual(changed, [])
        provenance = self.definition().provenance
        self.assertEqual(provenance.layers["mouth/d"].seed, 99)
        self.assertEqual(provenance.layers["mouth/c"].seed, 11)
        self.assertEqual(provenance.seeds, [8, 11, 99])
        self.assertEqual(self.draft().regions, REGIONS)
        self.assertEqual(sorted(made.layers), LAYERS)

    def test_a_made_again_variant_uses_the_stored_regions_and_replaces_its_layer(self) -> None:
        self.picked()
        variants(self.store, "max", 11, [], self.studio)
        moved = REGIONS.model_copy(update={"mouth": Box(left=0, top=200, right=256, bottom=384)})
        studio.save(
            self.directory / "draft.yml", self.draft().model_copy(update={"regions": moved})
        )
        before = (self.directory / "layers" / "mouth" / "c.png").read_bytes()
        variants(self.store, "max", 12, ["mouth/c"], self.studio)
        self.assertNotEqual((self.directory / "layers" / "mouth" / "c.png").read_bytes(), before)
        self.assertEqual(bounds(self.layer("mouth/c"))[1], 190)
        self.assertEqual(self.draft().regions, moved)

    def test_making_every_layer_again_drops_the_layers_of_removed_poses(self) -> None:
        self.write_brief(poses={"wave": "waves"})
        self.picked()
        variants(self.store, "max", 11, [], self.studio)
        self.write_brief()
        made = variants(self.store, "max", 11, [], self.studio)
        self.assertFalse((self.directory / "layers" / "poses").exists())
        self.assertEqual(sorted(made.layers), LAYERS)
        self.assertNotIn("poses/wave", self.definition().provenance.layers)

    def test_only_a_planned_variant_can_be_made_again_once_every_layer_exists(self) -> None:
        self.picked()
        with self.assertRaises(CharacterError) as raised:
            variants(self.store, "max", 11, ["mouth/d"], self.studio)
        self.assertEqual(
            self.problems(raised.exception),
            [
                (
                    f"{self.directory / 'draft.yml'}: regions: are not found yet; make every "
                    "layer before one is made again"
                )
            ],
        )
        with self.assertRaises(CharacterError) as raised:
            variants(self.store, "max", 11, ["mouth/g", "body", "mouth/a"], self.studio)
        known = ", ".join(["eyes-closed", *(f"mouth/{shape}" for shape in "abcdef")])
        brief_path = self.directory / "generation.yml"
        self.assertEqual(
            self.problems(raised.exception),
            [
                f"{brief_path}: --only {name}: is not a variant of the character, which has {known}"
                for name in ("mouth/g", "body")
            ],
        )
        self.assertEqual(self.painter.calls, [])

    def test_variants_need_a_picked_base_that_the_draft_holds(self) -> None:
        candidates(self.store, "max", 7, self.studio)
        path = self.directory / "draft.yml"
        with self.assertRaises(CharacterError) as raised:
            variants(self.store, "max", 11, [], self.studio)
        self.assertEqual(
            self.problems(raised.exception),
            [f"{path}: base: no candidate is picked; run animonio character pick"],
        )
        studio.save(path, self.draft().model_copy(update={"base": 3}))
        with self.assertRaises(CharacterError) as raised:
            variants(self.store, "max", 11, [], self.studio)
        self.assertEqual(
            self.problems(raised.exception), [f"{path}: base: candidate 3 is not in the draft"]
        )
        studio.save(path, self.draft().model_copy(update={"base": 2}))
        base = self.directory / "candidates" / "2.png"
        base.unlink()
        with self.assertRaises(CharacterError) as raised:
            variants(self.store, "max", 11, [], self.studio)
        self.assertEqual(
            self.problems(raised.exception), [f"{base}: cannot be read: No such file or directory"]
        )
        base.write_bytes(b"junk")
        with self.assertRaises(CharacterError) as raised:
            variants(self.store, "max", 11, [], self.studio)
        self.assertEqual(self.problems(raised.exception), [f"{base}: is not a readable image"])
        base.write_bytes(png(character((256, 400), 8)))
        with self.assertRaises(CharacterError) as raised:
            variants(self.store, "max", 11, [], self.studio)
        self.assertEqual(
            self.problems(raised.exception),
            [f"{base}: is 256x400 pixels, but the canvas is 256x384"],
        )
        with self.assertRaises(CharacterError):
            variants(self.store, "Max", 11, [], self.studio)
        (self.directory / "draft.yml").unlink()
        with self.assertRaises(CharacterError) as raised:
            variants(self.store, "max", 11, [], self.studio)
        self.assertEqual(
            self.problems(raised.exception),
            [f"{path}: is missing; run animonio character generate"],
        )

    def test_edits_that_change_nothing_cannot_place_the_regions(self) -> None:
        self.picked()

        def unchanged(workflow: Any, inputs: Sequence[tuple[str, str]], seed: int) -> bytes:
            given = dict(inputs)
            if workflow.path.stem == "remove-background":
                return self.painter(workflow, inputs, seed)
            return Path(given["image"]).read_bytes()

        layers = self.directory / "layers"
        layers.mkdir()
        (layers / "body.png").write_bytes(b"earlier")
        with self.assertRaises(CharacterError) as raised:
            variants(self.store, "max", 11, [], Studio(WORKFLOWS, unchanged))
        self.assertEqual(
            self.problems(raised.exception),
            [
                (
                    f"{self.directory / 'variants'}: the mouth shapes do not differ from the "
                    "base; run animonio character variants again with another seed"
                )
            ],
        )
        self.assertEqual((layers / "body.png").read_bytes(), b"earlier")
        self.assertIsNone(self.draft().regions)


class ComfyUITest(unittest.TestCase):
    def test_the_runner_runs_a_workflow_on_comfyui_and_returns_its_first_image(self) -> None:
        workflow = load_workflow(WORKFLOWS / "text-to-image.yml")
        outputs = {"13": {"images": [image("a_00001_.png"), image("a_00002_.png")]}}
        fake = FakeComfyUI(
            events=succeeded(event("executing", node="11")),
            histories={PROMPT_ID: Reply(200, history(outputs))},
            files={"a_00001_.png": b"first", "a_00002_.png": b"second"},
        )
        reported: list[tuple[Any, Progress]] = []

        def progress(found: Any, update: Progress) -> None:
            reported.append((found, update))

        with fake:
            run = studio.comfyui(Generation(url=fake.url, timeout=5), progress)
            data = run(workflow, [("prompt", "a fox"), ("width", "64"), ("height", "32")], 5)
        self.assertEqual(data, b"first")
        self.assertEqual(reported, [(workflow, Started("11", "SamplerCustomAdvanced"))])
        (submitted,) = fake.prompts
        self.assertEqual(submitted["prompt"]["7"]["inputs"]["noise_seed"], 5)
