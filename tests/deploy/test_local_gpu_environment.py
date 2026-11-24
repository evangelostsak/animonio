import json
import os
import subprocess
import unittest
from typing import Any

import yaml

from tests.deploy.controller import LOCAL_HOST, in_controller, in_stack, make, run, start_fresh
from tests.repository import ROOT, cache_variable, recap

NVIDIA = yaml.safe_load(
    (ROOT / "roles" / "nvidia" / "vars" / "main.yml").read_text(encoding="utf-8")
)
LIST_GPUS = ("nvidia-smi", "--list-gpus")
LISTED_SERVICES = ["comfyui", "speech"]
UNKNOWN_DEVICE = "nvidia.com/gpu=99"
WORKFLOWS = "/usr/share/animonio/workflows"
GENERATED = "/var/lib/animonio/deploy-test/generated"
PROMPT = "a flat cartoon fox with a red scarf on a plain white background"
CHARACTERS = "/var/lib/animonio/deploy-test/characters"
TESTER = f"{CHARACTERS}/tester"
BRIEF = {
    "name": "Tester",
    "voice": {"engine": "speech", "model": "kokoro", "voice": "af_heart"},
    "description": "A cheerful fox in a red scarf",
    "style": "flat cartoon with thick outlines",
    "canvas": {"width": 512, "height": 768},
    "candidates": 2,
    "poses": {"wave": "raises the right paw and waves"},
}
LAYERS = [
    "body",
    "eyes-closed",
    "eyes-open",
    "head",
    *(f"mouth/{shape}" for shape in "abcdef"),
    "poses/wave",
]
WRITE = (
    "import pathlib, sys; path = pathlib.Path(sys.argv[1]); "
    "path.parent.mkdir(parents=True, exist_ok=True); path.write_text(sys.argv[2])"
)
DIGESTS = (
    "import hashlib, json, pathlib, sys; root = pathlib.Path(sys.argv[1]); "
    "print(json.dumps({p.relative_to(root).with_suffix('').as_posix(): "
    "hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob('*.png'))}))"
)


def generate(workflow: str, output: str, *inputs: str) -> subprocess.CompletedProcess[str]:
    return in_stack(
        *("exec", "-T", "worker", "animonio", "generate", "--engines", "/etc/animonio/engines.yml"),
        *("--workflow", f"{WORKFLOWS}/{workflow}.yml", "--seed", "7"),
        *(item for given in inputs for item in ("--input", given)),
        *("--output", f"{GENERATED}/{output}"),
    )


def digest(path: str) -> str:
    return in_stack("exec", "-T", "worker", "sha256sum", path).stdout.split(" ")[0]


def character(action: str, *arguments: str) -> subprocess.CompletedProcess[str]:
    tools = ("--engines", "/etc/animonio/engines.yml", "--workflows", WORKFLOWS)
    return in_stack(
        *("exec", "-T", "worker", "animonio", "character", action, "--characters", CHARACTERS),
        *(tools if action in {"generate", "variants"} else ()),
        *arguments,
    )


def layer_digests() -> dict[str, str]:
    found = in_stack("exec", "-T", "worker", "python", "-c", DIGESTS, f"{TESTER}/layers")
    return dict(json.loads(found.stdout))


def gpus(result: subprocess.CompletedProcess[str]) -> list[str]:
    return [line for line in result.stdout.splitlines() if line.startswith("GPU ")]


def gpu_container(docker: tuple[str, ...]) -> subprocess.CompletedProcess[str]:
    return run(
        *docker,
        "run",
        "--rm",
        "--device",
        NVIDIA["nvidia_gpu_device"],
        NVIDIA["nvidia_smoke_image"],
        *LIST_GPUS,
    )


def local_deploy(tags: str, overrides: dict[str, object]) -> subprocess.CompletedProcess[str]:
    variables = {
        "animonio_version": os.environ["ANIMONIO_APP_IMAGE"].rsplit(":", 1)[1],
        "animonio_gpu": True,
        "animonio_download_cache": cache_variable(),
        **overrides,
    }
    return in_controller(
        "ansible-playbook",
        "--inventory",
        "inventories/local",
        "--tags",
        tags,
        "--extra-vars",
        json.dumps(variables),
        "playbooks/site.yml",
    )


def services_seeing_a_gpu() -> list[str]:
    services = in_stack("config", "--services").stdout.split()
    return sorted(
        service for service in services if gpus(in_stack("exec", "-T", service, *LIST_GPUS))
    )


class LocalGpuEnvironmentTest(unittest.TestCase):
    host_gpus: list[str]
    first: subprocess.CompletedProcess[str]
    second: subprocess.CompletedProcess[str]
    toolkit: subprocess.CompletedProcess[str]
    controller_gpus: list[str]
    nested_gpus: list[str]
    default_access: list[str]
    drawn: subprocess.CompletedProcess[str]
    redrawn: subprocess.CompletedProcess[str]
    edited: subprocess.CompletedProcess[str]
    cut_out: subprocess.CompletedProcess[str]
    candidates: subprocess.CompletedProcess[str]
    picked: subprocess.CompletedProcess[str]
    made: subprocess.CompletedProcess[str]
    validated: subprocess.CompletedProcess[str]
    reviewed: subprocess.CompletedProcess[str]
    remade: subprocess.CompletedProcess[str]
    frozen: subprocess.CompletedProcess[str]
    first_layers: dict[str, str]
    second_layers: dict[str, str]
    manifest: dict[str, Any]
    ports: object
    listed: subprocess.CompletedProcess[str]
    listed_access: list[str]
    unknown: subprocess.CompletedProcess[str]

    @classmethod
    def setUpClass(cls) -> None:
        host = gpu_container(("docker",))
        cls.host_gpus = gpus(host)
        if host.returncode != 0 or not cls.host_gpus:
            reason = (
                f"Docker on this host hands out no NVIDIA GPU as {NVIDIA['nvidia_gpu_device']}: "
                f"{(host.stderr or host.stdout).strip()}"
            )
            raise unittest.SkipTest(reason)
        start_fresh(cls.addClassCleanup)
        cls.first = make("up", "GPU=true")
        cls.second = make("up", "GPU=true")
        cls.toolkit = in_controller(
            "dpkg-query",
            "--show",
            "--showformat",
            "${Version} ${Status}\n",
            *NVIDIA["nvidia_packages"],
        )
        cls.controller_gpus = gpus(in_controller(*LIST_GPUS))
        cls.nested_gpus = gpus(
            gpu_container(("docker", "compose", "exec", "-T", "controller", "docker"))
        )
        cls.default_access = services_seeing_a_gpu()
        cls.generate_with_every_workflow()
        cls.generate_a_character()
        services = json.loads(in_stack("config", "--format", "json").stdout)["services"]
        cls.ports = services["comfyui"].get("ports")
        cls.listed = local_deploy("animonio", {"animonio_gpu_services": LISTED_SERVICES})
        cls.listed_access = services_seeing_a_gpu()
        cls.unknown = local_deploy("nvidia", {"nvidia_gpu_device": UNKNOWN_DEVICE})

    @classmethod
    def generate_with_every_workflow(cls) -> None:
        size = ("width=512", "height=512")
        cls.drawn = generate("text-to-image", "first", f"prompt={PROMPT}", *size)
        in_stack("restart", "comfyui")
        in_stack("up", "--wait", "comfyui")
        cls.redrawn = generate("text-to-image", "second", f"prompt={PROMPT}", *size)
        reference = f"reference={GENERATED}/first/image-1.png"
        cls.edited = generate("edit-image", "edited", "instruction=close the eyes", reference)
        cls.cut_out = generate(
            "remove-background", "cut-out", f"image={GENERATED}/first/image-1.png"
        )

    @classmethod
    def generate_a_character(cls) -> None:
        brief = yaml.safe_dump(BRIEF, sort_keys=False)
        in_stack("exec", "-T", "worker", "python", "-c", WRITE, f"{TESTER}/generation.yml", brief)
        cls.candidates = character("generate", "--seed", "7", "tester")
        cls.picked = character("pick", "tester", "1")
        cls.made = character("variants", "--seed", "11", "tester")
        cls.validated = character("validate", "tester")
        cls.reviewed = character("sheet", "--output", f"{CHARACTERS}/tester.svg", "tester")
        cls.first_layers = layer_digests()
        cls.remade = character("variants", "--seed", "12", "--only", "mouth/d", "tester")
        cls.second_layers = layer_digests()
        cls.frozen = character("freeze", "tester")
        manifest = in_stack("exec", "-T", "worker", "cat", f"{TESTER}/v1/manifest.yml")
        cls.manifest = yaml.safe_load(manifest.stdout) or {}

    def test_first_run_deploys_into_a_fresh_controller(self) -> None:
        self.assertEqual(self.first.returncode, 0, self.first.stdout[-4000:])
        counts = recap(self.first.stdout)[LOCAL_HOST]
        self.assertEqual((counts["unreachable"], counts["failed"]), (0, 0))
        self.assertGreater(counts["changed"], 0)

    def test_controller_holds_the_pinned_toolkit(self) -> None:
        self.assertEqual(self.toolkit.returncode, 0, self.toolkit.stderr)
        self.assertEqual(
            self.toolkit.stdout.splitlines(),
            [f"{NVIDIA['nvidia_toolkit_version']} hold ok installed"]
            * len(NVIDIA["nvidia_packages"]),
        )

    def test_second_run_changes_nothing(self) -> None:
        self.assertEqual(self.second.returncode, 0, self.second.stdout[-4000:])
        self.assertEqual(recap(self.second.stdout)[LOCAL_HOST]["changed"], 0)

    def test_controller_sees_every_gpu_of_the_workstation(self) -> None:
        self.assertEqual(self.controller_gpus, self.host_gpus)

    def test_containers_inside_the_controller_see_every_gpu(self) -> None:
        self.assertEqual(self.nested_gpus, self.host_gpus)

    def test_only_the_generation_service_gets_the_gpu(self) -> None:
        self.assertEqual(self.default_access, ["comfyui"])

    def test_the_generation_service_publishes_no_port(self) -> None:
        self.assertIsNone(self.ports)

    def test_flux2_klein_draws_the_same_image_for_the_same_prompt_and_seed(self) -> None:
        for job, output in ((self.drawn, "first"), (self.redrawn, "second")):
            with self.subTest(output=output):
                self.assertEqual(job.returncode, 0, job.stderr[-4000:])
                self.assertIn("(SamplerCustomAdvanced): step 4 of 4", job.stderr)
        self.assertEqual(
            digest(f"{GENERATED}/first/image-1.png"), digest(f"{GENERATED}/second/image-1.png")
        )

    def test_flux2_klein_edits_and_birefnet_cuts_out_the_drawn_image(self) -> None:
        for job, output in ((self.edited, "edited"), (self.cut_out, "cut-out")):
            with self.subTest(output=output):
                self.assertEqual(job.returncode, 0, job.stderr[-4000:])
                self.assertEqual(
                    job.stdout, f"{GENERATED}/{output}/image-1.png: image with seed 7\n"
                )

    def test_a_described_character_is_drawn_picked_made_and_reviewed(self) -> None:
        for job in (self.candidates, self.picked, self.made, self.validated, self.reviewed):
            with self.subTest(command=job.args[-3:]):
                self.assertEqual(job.returncode, 0, job.stderr[-4000:])
        self.assertEqual(
            self.candidates.stdout,
            f"{TESTER}/candidates/1.png: candidate 1 with seed 7\n"
            f"{TESTER}/candidates/2.png: candidate 2 with seed 8\n",
        )
        self.assertIn("(SamplerCustomAdvanced): step 4 of 4", self.candidates.stderr)
        self.assertEqual(self.picked.stdout, f"{TESTER}: candidate 1 with seed 7 is the base\n")
        self.assertEqual(self.made.stdout, f"{TESTER}: 11 layers made\n")
        self.assertEqual(self.validated.stdout, f"{TESTER}: valid\n")
        self.assertEqual(sorted(self.first_layers), LAYERS)

    def test_making_one_mouth_again_leaves_every_other_layer_unchanged(self) -> None:
        self.assertEqual(self.remade.returncode, 0, self.remade.stderr[-4000:])
        self.assertEqual(self.remade.stdout, f"{TESTER}: 11 layers made\n")
        self.assertEqual(
            {name: sha for name, sha in self.second_layers.items() if name != "mouth/d"},
            {name: sha for name, sha in self.first_layers.items() if name != "mouth/d"},
        )

    def test_the_frozen_manifest_records_what_made_every_layer(self) -> None:
        self.assertEqual(self.frozen.returncode, 0, self.frozen.stderr[-4000:])
        self.assertEqual(self.frozen.stdout, f"{TESTER}/v1: frozen as tester@v1\n")
        provenance = self.manifest["provenance"]
        layers = provenance["layers"]
        self.assertEqual(sorted(layers), [name for name in LAYERS if name != "head"])
        self.assertEqual(layers["body"]["workflow"], "text-to-image")
        self.assertEqual(layers["body"]["seed"], 7)
        self.assertEqual(layers["mouth/d"]["seed"], 12)
        self.assertEqual(layers["mouth/c"]["seed"], 11)
        self.assertIn("wide open", layers["mouth/d"]["prompt"])
        self.assertEqual(provenance["seeds"], [7, 11, 12])
        self.assertEqual(
            sorted(provenance["workflows"]), ["edit-in-place", "remove-background", "text-to-image"]
        )
        self.assertEqual(
            sorted(model["name"] for model in provenance["models"]),
            [
                "birefnet.safetensors",
                "flux-2-klein-4b-fp8.safetensors",
                "flux2-vae.safetensors",
                "qwen_3_4b.safetensors",
            ],
        )

    def test_exactly_the_listed_gpu_services_get_the_gpu(self) -> None:
        self.assertEqual(self.listed.returncode, 0, self.listed.stdout[-4000:])
        self.assertEqual(self.listed_access, LISTED_SERVICES)

    def test_smoke_task_fails_the_deploy_when_a_container_lists_no_gpu(self) -> None:
        self.assertNotEqual(self.unknown.returncode, 0)
        self.assertIn(
            f"A container on {LOCAL_HOST} lists no GPU through {UNKNOWN_DEVICE}",
            self.unknown.stdout,
        )
        self.assertEqual(recap(self.unknown.stdout)[LOCAL_HOST]["failed"], 1)
