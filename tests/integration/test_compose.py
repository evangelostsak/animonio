import json
import os
import subprocess
import unittest
from typing import Any

from tests.repository import ROOT

CONTROLLER_IMAGE = "animonio/controller:0.1.0-0123456789ab"


def compose_config(environment: dict[str, str], *files: str) -> subprocess.CompletedProcess[str]:
    inherited = {
        name: value for name, value in os.environ.items() if name != "ANIMONIO_CONTROLLER_IMAGE"
    }
    file_arguments = [argument for name in files for argument in ("--file", name)]
    return subprocess.run(
        [
            "docker",
            "compose",
            *file_arguments,
            "--env-file",
            os.devnull,
            "config",
            "--format",
            "json",
        ],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
        env={**inherited, **environment},
    )


def controller(*files: str) -> dict[str, Any]:
    result = compose_config({"ANIMONIO_CONTROLLER_IMAGE": CONTROLLER_IMAGE}, *files)
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    service: dict[str, Any] = json.loads(result.stdout)["services"]["controller"]
    return service


class ComposeTest(unittest.TestCase):
    def test_missing_controller_image_is_refused_by_name(self) -> None:
        result = compose_config({})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(
            "ANIMONIO_CONTROLLER_IMAGE is required; start the stack with make up", result.stderr
        )

    def test_controller_boots_the_local_image_privileged_with_its_own_init(self) -> None:
        service = controller()
        self.assertEqual(
            (service["image"], service["pull_policy"], service["privileged"]),
            (CONTROLLER_IMAGE, "never", True),
        )
        self.assertEqual((service["entrypoint"], service["command"]), (None, None))

    def test_docker_state_lives_on_named_volumes(self) -> None:
        volumes = {volume["target"]: volume["type"] for volume in controller()["volumes"]}
        self.assertEqual(volumes["/var/lib/docker"], "volume")
        self.assertEqual(volumes["/var/lib/containerd"], "volume")

    def test_repository_is_mounted_read_only_at_the_working_directory(self) -> None:
        service = controller()
        workspace = next(
            volume for volume in service["volumes"] if volume["target"] == "/workspace"
        )
        self.assertEqual(
            (workspace["type"], workspace["source"], workspace["read_only"]),
            ("bind", str(ROOT), True),
        )
        self.assertEqual(service["working_dir"], "/workspace")

    def test_controller_gets_no_gpu_by_default(self) -> None:
        self.assertNotIn("devices", controller())

    def test_gpu_file_adds_only_every_nvidia_gpu_as_a_cdi_device(self) -> None:
        service = controller("compose.yml", "compose-gpu.yml")
        devices = service.pop("devices")
        self.assertEqual([device["source"] for device in devices], ["nvidia.com/gpu=all"])
        self.assertEqual(service, controller())
