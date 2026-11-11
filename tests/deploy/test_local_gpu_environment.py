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
LISTED_SERVICE = "speech"
UNKNOWN_DEVICE = "nvidia.com/gpu=99"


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
        cls.listed = local_deploy("animonio", {"animonio_gpu_services": [LISTED_SERVICE]})
        cls.listed_access = services_seeing_a_gpu()
        cls.unknown = local_deploy("nvidia", {"nvidia_gpu_device": UNKNOWN_DEVICE})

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

    def test_no_service_gets_a_gpu_while_none_is_a_gpu_service(self) -> None:
        self.assertEqual(self.default_access, [])

    def test_exactly_the_listed_gpu_services_get_the_gpu(self) -> None:
        self.assertEqual(self.listed.returncode, 0, self.listed.stdout[-4000:])
        self.assertEqual(self.listed_access, [LISTED_SERVICE])

    def test_smoke_task_fails_the_deploy_when_a_container_lists_no_gpu(self) -> None:
        self.assertNotEqual(self.unknown.returncode, 0)
        self.assertIn(
            f"A container on {LOCAL_HOST} lists no GPU through {UNKNOWN_DEVICE}",
            self.unknown.stdout,
        )
        self.assertEqual(recap(self.unknown.stdout)[LOCAL_HOST]["failed"], 1)
