import json
import os
import subprocess
import unittest

import yaml

from tests.deploy.controller import LOCAL_HOST, in_controller, in_stack, make, run, start_fresh
from tests.repository import ROOT, recap

NVIDIA = yaml.safe_load(
    (ROOT / "roles" / "nvidia" / "vars" / "main.yml").read_text(encoding="utf-8")
)
LIST_GPUS = ("nvidia-smi", "--list-gpus")
LISTED_SERVICES = ["comfyui", "speech"]
UNKNOWN_DEVICE = "nvidia.com/gpu=99"
WORKFLOWS = "/usr/share/animonio/workflows"
GENERATED = "/var/lib/animonio/deploy-test/generated"
PROMPT = "a flat cartoon fox with a red scarf on a plain white background"


def generate(workflow: str, output: str, *inputs: str) -> subprocess.CompletedProcess[str]:
    return in_stack(
        *("exec", "-T", "worker", "animonio", "generate", "--engines", "/etc/animonio/engines.yml"),
        *("--workflow", f"{WORKFLOWS}/{workflow}.yml", "--seed", "7"),
        *(item for given in inputs for item in ("--input", given)),
        *("--output", f"{GENERATED}/{output}"),
    )


def digest(path: str) -> str:
    return in_stack("exec", "-T", "worker", "sha256sum", path).stdout.split(" ")[0]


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
