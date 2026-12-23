import json
import re
import unittest
from pathlib import Path
from typing import Any

import yaml

from animonio.generation.workflow import GRAPH_SUFFIX, load_workflow
from tests.repository import ROOT

WORKFLOWS = ROOT / "workflows"
ROLE = ROOT / "roles" / "animonio"
CONTEXT = ROLE / "files" / "comfyui"
MODELS = yaml.safe_load((ROLE / "vars" / "models.yml").read_text(encoding="utf-8"))
MANIFEST: dict[str, Any] = MODELS["animonio_comfyui_manifest"]
BASE_MODELS: list[str] = MODELS["animonio_comfyui_base_models"]
ROLE_VARS = yaml.safe_load((ROLE / "vars" / "main.yml").read_text(encoding="utf-8"))
TOOLS = (ROOT / "docs" / "architecture" / "tools.md").read_text(encoding="utf-8")
MODEL_INPUTS = {
    ("UNETLoader", "unet_name"): "diffusion_models",
    ("CLIPLoader", "clip_name"): "text_encoders",
    ("VAELoader", "vae_name"): "vae",
    ("LoadBackgroundRemovalModel", "bg_removal_name"): "background_removal",
    ("LoraLoaderModelOnly", "lora_name"): "loras",
    ("ModelPatchLoader", "name"): "model_patches",
    ("AudioEncoderLoader", "audio_encoder_name"): "audio_encoders",
}
OPTIONAL_MODELS = {"talking-portrait": ["infinitetalk"]}
PINNED_URL = re.compile(
    r"^https://huggingface\.co/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+/resolve/[0-9a-f]{40}/\S+$"
)
SHA256 = re.compile(r"^[0-9a-f]{64}$")
FILE_FIELDS = ["directory", "license", "name", "sha256", "url"]


def manifest_files(models: list[str]) -> list[dict[str, str]]:
    return [file for model in models for file in MANIFEST[model]["files"]]


def name(path: Path) -> str:
    return path.relative_to(WORKFLOWS).with_suffix("").as_posix()


def declarations() -> list[Path]:
    return sorted(WORKFLOWS.rglob("*.yml"))


def provided(workflow: str) -> list[dict[str, str]]:
    return manifest_files(BASE_MODELS + OPTIONAL_MODELS.get(workflow, []))


def graphs() -> dict[str, dict[str, Any]]:
    return {
        name(path): json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(WORKFLOWS.rglob(f"*{GRAPH_SUFFIX}"))
    }


class WorkflowTest(unittest.TestCase):
    def test_every_declaration_loads_with_its_graph_and_every_graph_is_declared(self) -> None:
        self.assertEqual(
            [name(path) for path in declarations()],
            [
                "edit-image",
                "edit-in-place",
                "references-to-image/1",
                "references-to-image/2",
                "references-to-image/3",
                "remove-background",
                "talking-portrait",
                "text-to-image",
            ],
        )
        for path in declarations():
            with self.subTest(workflow=name(path)):
                load_workflow(path)
        self.assertEqual(sorted(graphs()), [name(path) for path in declarations()])

    def test_every_model_a_workflow_loads_is_a_file_of_its_models_in_its_folder(self) -> None:
        for workflow, graph in graphs().items():
            files = {(file["directory"], file["name"]) for file in provided(workflow)}
            for node, entry in graph.items():
                for field, value in entry["inputs"].items():
                    folder = MODEL_INPUTS.get((entry["class_type"], field))
                    with self.subTest(workflow=workflow, node=node, input=field):
                        if folder is not None:
                            self.assertIn((folder, value), files)
                        else:
                            self.assertFalse(str(value).endswith(".safetensors"), value)

    def test_an_optional_model_is_a_manifest_model_outside_the_base_models(self) -> None:
        self.assertLessEqual(set(OPTIONAL_MODELS), set(graphs()))
        for workflow, models in OPTIONAL_MODELS.items():
            for model in models:
                with self.subTest(workflow=workflow, model=model):
                    self.assertIn(model, MANIFEST)
                    self.assertNotIn(model, BASE_MODELS)

    def test_every_declaration_lists_the_model_files_its_graph_loads_with_their_sha256(
        self,
    ) -> None:
        for path in declarations():
            digests = {file["name"]: file["sha256"] for file in provided(name(path))}
            workflow = load_workflow(path)
            loaded = {
                value
                for entry in workflow.graph.values()
                for field, value in entry["inputs"].items()
                if (entry["class_type"], field) in MODEL_INPUTS
            }
            with self.subTest(workflow=name(path)):
                self.assertEqual(
                    workflow.declaration.models, {name: digests[name] for name in loaded}
                )


class ManifestTest(unittest.TestCase):
    def test_the_base_models_are_flux2_klein_4b_and_birefnet(self) -> None:
        self.assertEqual(BASE_MODELS, ["flux2-klein-4b", "birefnet"])
        self.assertLessEqual(set(BASE_MODELS), set(MANIFEST))

    def test_every_model_names_its_project_from_the_tool_survey(self) -> None:
        for name, model in MANIFEST.items():
            with self.subTest(model=name):
                self.assertEqual(sorted(model), ["description", "files", "project"])
                self.assertIn(f"]({model['project']})", TOOLS)
                self.assertTrue(model["files"])

    def test_every_file_has_a_pinned_source_a_license_and_a_sha256(self) -> None:
        for file in manifest_files(list(MANIFEST)):
            with self.subTest(file=file["name"]):
                self.assertEqual(sorted(file), FILE_FIELDS)
                self.assertRegex(file["url"], PINNED_URL)
                self.assertTrue(file["url"].endswith(f"/{file['name']}"), file["url"])
                self.assertRegex(file["sha256"], SHA256)
                self.assertRegex(file["license"], r"^[A-Za-z0-9.-]+$")

    def test_a_file_shared_by_models_is_the_same_file_everywhere(self) -> None:
        seen: dict[tuple[str, str], dict[str, str]] = {}
        for file in manifest_files(list(MANIFEST)):
            key = (file["directory"], file["name"])
            with self.subTest(file=key):
                self.assertEqual(seen.setdefault(key, file), file)


class ImageTest(unittest.TestCase):
    def test_comfyui_is_pinned_to_a_full_commit(self) -> None:
        dockerfile = (CONTEXT / "Dockerfile").read_text(encoding="utf-8")
        self.assertRegex(dockerfile, r"(?m)^ARG COMFYUI_COMMIT=[0-9a-f]{40}$")
        self.assertRegex(dockerfile, r"(?m)^ARG COMFYUI_SHA256=[0-9a-f]{64}$")

    def test_the_deployed_and_the_tested_torch_have_a_lock_that_make_regenerates(self) -> None:
        makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
        for torch in (ROLE_VARS["animonio_comfyui_torch"], "cpu"):
            with self.subTest(torch=torch):
                self.assertTrue((CONTEXT / f"requirements-{torch}.txt").is_file())
                self.assertIn(f"$(call comfyui_lock,{torch})", makefile)
