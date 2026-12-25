import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

import yaml

from animonio.environment.definition import Making
from animonio.generation.client import GenerationError, Progress, Started
from animonio.generation.generate import Generated, Request, generate, stored
from animonio.generation.workflow import load_workflow
from animonio.spec.engines import Generation
from animonio.spec.problems import SpecError
from tests.unit.generation.fakes import (
    PROMPT_ID,
    FakeComfyUI,
    Reply,
    event,
    history,
    image,
    succeeded,
)
from tests.unit.spec.test_workflow import declaration

GRAPH: dict[str, Any] = {
    "1": {"class_type": "LoadImage", "inputs": {"image": "reference.png"}},
    "4": {"class_type": "CLIPTextEncode", "inputs": {"text": ""}},
    "7": {"class_type": "RandomNoise", "inputs": {"noise_seed": 0}},
    "13": {"class_type": "SaveImage", "inputs": {"filename_prefix": "x"}},
    "14": {"class_type": "SaveImage", "inputs": {"filename_prefix": "y"}},
}
INPUTS = {
    "prompt": {
        "description": "Prompt.",
        "type": "text",
        "targets": [{"node": "4", "input": "text"}],
    },
    "reference": {
        "description": "Reference.",
        "type": "image",
        "targets": [{"node": "1", "input": "image"}],
    },
}
OUTPUTS = {
    "image": {"description": "Image.", "node": "13"},
    "mask": {"description": "Mask.", "node": "14"},
}
REFERENCE = b"\x89PNG reference"
STORED = hashlib.sha256(REFERENCE).hexdigest() + ".png"


class GenerateTest(unittest.TestCase):
    directory: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        self.reference = self.directory / "Reference.PNG"
        self.reference.write_bytes(REFERENCE)
        path = self.directory / "draw.yml"
        path.write_text(
            yaml.safe_dump(declaration(inputs=INPUTS, outputs=OUTPUTS)), encoding="utf-8"
        )
        path.with_suffix(".json").write_text(json.dumps(GRAPH), encoding="utf-8")
        self.workflow = load_workflow(path)
        self.output = self.directory / "out" / "fox"

    def request(self, **overrides: str) -> Request:
        pairs = {"prompt": "a fox", "reference": str(self.reference), **overrides}
        return Request(self.workflow, list(pairs.items()), 42)

    def run_with(self, fake: FakeComfyUI, request: Request | None = None) -> Generated:
        reported: list[Progress] = []
        with fake:
            generated = generate(
                request or self.request(),
                Generation(url=fake.url, timeout=5),
                self.output,
                reported.append,
            )
        self.assertEqual(reported, [Started("13", "SaveImage")])
        return generated

    def test_images_are_uploaded_the_workflow_runs_and_every_output_is_downloaded(self) -> None:
        outputs = {
            "13": {"images": [image("x_00001_.png"), image("x_00002_.png")]},
            "14": {"images": [image("y_00001_.webp")]},
        }
        fake = FakeComfyUI(
            events=succeeded(event("executing", node="13")),
            histories={PROMPT_ID: Reply(200, history(outputs))},
            files={"x_00001_.png": b"one", "x_00002_.png": b"two", "y_00001_.webp": b"mask"},
        )
        generated = self.run_with(fake)
        self.assertEqual(
            generated.images,
            {
                "image": [self.output / "image-1.png", self.output / "image-2.png"],
                "mask": [self.output / "mask-1.webp"],
            },
        )
        self.assertEqual(
            [path.read_bytes() for paths in generated.images.values() for path in paths],
            [b"one", b"two", b"mask"],
        )
        self.assertEqual([upload["filename"] for upload in fake.uploads], [STORED])
        (submitted,) = fake.prompts
        self.assertEqual(submitted["prompt"]["1"]["inputs"], {"image": STORED})
        self.assertEqual(submitted["prompt"]["4"]["inputs"], {"text": "a fox"})
        self.assertEqual(submitted["prompt"]["7"]["inputs"], {"noise_seed": 42})

    def test_a_record_beside_the_images_says_what_made_them(self) -> None:
        outputs = {
            "13": {"images": [image("x_00001_.png")]},
            "14": {"images": [image("y_00001_.png")]},
        }
        fake = FakeComfyUI(
            events=succeeded(event("executing", node="13")),
            histories={PROMPT_ID: Reply(200, history(outputs))},
            files={"x_00001_.png": b"one", "y_00001_.png": b"mask"},
        )
        self.run_with(fake)
        graph = (self.directory / "draw.json").read_bytes()
        record = yaml.safe_load((self.output / "made.yml").read_text(encoding="utf-8"))
        self.assertEqual(
            Making.model_validate(record).model_dump(exclude_none=True),
            {
                "generated": {
                    "workflow": "draw.yml",
                    "sha256": hashlib.sha256(graph).hexdigest(),
                    "models": self.workflow.declaration.models,
                    "seed": 42,
                    "inputs": {"prompt": "a fox", "reference": STORED},
                }
            },
        )

    def test_a_new_run_replaces_the_images_of_an_earlier_run(self) -> None:
        self.output.mkdir(parents=True)
        (self.output / "image-1.png").write_bytes(b"earlier")
        outputs = {
            "13": {"images": [image("x_00001_.png")]},
            "14": {"images": [image("y_00001_.png")]},
        }
        fake = FakeComfyUI(
            events=succeeded(event("executing", node="13")),
            histories={PROMPT_ID: Reply(200, history(outputs))},
            files={"x_00001_.png": b"later", "y_00001_.png": b"mask"},
        )
        self.run_with(fake)
        self.assertEqual((self.output / "image-1.png").read_bytes(), b"later")

    def test_an_output_without_images_fails(self) -> None:
        outputs = {"13": {"images": [image("x_00001_.png")]}}
        fake = FakeComfyUI(
            events=succeeded(event("executing", node="13")),
            histories={PROMPT_ID: Reply(200, history(outputs))},
            files={"x_00001_.png": b"one"},
        )
        with self.assertRaises(GenerationError) as raised:
            self.run_with(fake)
        self.assertEqual(str(raised.exception), "output mask: node 14 saved no image")

    def test_bad_values_fail_before_anything_is_sent(self) -> None:
        fake = FakeComfyUI()
        with fake, self.assertRaises(SpecError):
            generate(
                self.request(reference=str(self.directory)),
                Generation(url=fake.url, timeout=5),
                self.output,
                print,
            )
        self.assertEqual(fake.requests, [])

    def test_an_unreadable_image_names_its_path(self) -> None:
        missing = self.directory / "missing.png"
        with self.assertRaises(GenerationError) as raised:
            stored(Generation(url="http://comfyui:8188", timeout=5), missing)
        self.assertEqual(
            str(raised.exception), f"{missing} cannot be read: No such file or directory"
        )
