import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from animonio import __version__
from tests.deploy.controller import (
    LOCAL_HOST,
    LOCAL_VARIABLES,
    PROJECT,
    in_controller,
    in_stack,
    make,
    project_resources,
    run,
    start_fresh,
    up,
)
from tests.repository import recap


class LocalEnvironmentTest(unittest.TestCase):
    first: subprocess.CompletedProcess[str]
    second: subprocess.CompletedProcess[str]
    resources: list[str]
    engine: subprocess.CompletedProcess[str]
    services: subprocess.CompletedProcess[str]
    containers: dict[str, dict[str, str]]
    cli: subprocess.CompletedProcess[str]
    output: Path
    rendered: subprocess.CompletedProcess[str]
    nvidia_files: subprocess.CompletedProcess[str]
    packages: subprocess.CompletedProcess[str]
    down: subprocess.CompletedProcess[str]
    remaining: list[str]

    @classmethod
    def setUpClass(cls) -> None:
        start_fresh(cls.addClassCleanup)
        cls.first = up()
        cls.second = up()
        cls.resources = project_resources()
        cls.engine = in_controller("docker", "version", "--format", "{{.Server.Version}}")
        cls.services = in_stack("config", "--services")
        listing = in_stack("ps", "--all", "--format", "json").stdout.splitlines()
        cls.containers = {entry["Service"]: entry for entry in map(json.loads, listing)}
        cls.cli = in_stack("exec", "-T", "worker", "animonio", "--version")
        workspace = tempfile.TemporaryDirectory()
        cls.addClassCleanup(workspace.cleanup)
        created = run(
            *(sys.executable, "-m", "animonio", "workspace", "new", workspace.name),
        )
        if created.returncode != 0:
            raise RuntimeError(created.stderr)
        cls.output = Path(workspace.name) / "videos" / "narrated-explainer.mp4"
        cls.rendered = make("render", f"WORKSPACE={workspace.name}", "PROJECT=narrated-explainer")
        cls.nvidia_files = in_controller("find", "/etc", "-name", "*nvidia*")
        cls.packages = in_controller("dpkg-query", "--show", "--showformat", "${Package}\n")
        cls.down = make("down", "PURGE=true")
        cls.remaining = project_resources()

    def test_first_run_deploys_the_local_inventory_into_a_fresh_controller(self) -> None:
        self.assertEqual(self.first.returncode, 0, self.first.stdout[-4000:])
        counts = recap(self.first.stdout)
        self.assertEqual(sorted(counts), [LOCAL_HOST])
        self.assertEqual((counts[LOCAL_HOST]["unreachable"], counts[LOCAL_HOST]["failed"]), (0, 0))
        self.assertGreater(counts[LOCAL_HOST]["changed"], 0)

    def test_second_run_changes_nothing(self) -> None:
        self.assertEqual(self.second.returncode, 0, self.second.stdout[-4000:])
        self.assertEqual(recap(self.second.stdout)[LOCAL_HOST]["changed"], 0)

    def test_controller_and_its_volumes_belong_to_their_own_project(self) -> None:
        self.assertEqual(
            self.resources,
            [f"{PROJECT}-controller-1", f"{PROJECT}_containerd-data", f"{PROJECT}_docker-data"],
        )

    def test_docker_runs_in_the_controller_at_the_local_inventory_version(self) -> None:
        self.assertEqual(self.engine.returncode, 0, self.engine.stderr)
        self.assertEqual(self.engine.stdout.strip(), LOCAL_VARIABLES["docker_version"])

    def test_every_application_service_is_healthy(self) -> None:
        self.assertEqual(self.services.returncode, 0, self.services.stderr)
        services = self.services.stdout.split()
        self.assertTrue(services)
        self.assertEqual(sorted(self.containers), sorted(services))
        for service, container in self.containers.items():
            with self.subTest(service=service):
                self.assertEqual((container["State"], container["Health"]), ("running", "healthy"))

    def test_worker_runs_the_animonio_cli(self) -> None:
        self.assertEqual(self.cli.returncode, 0, self.cli.stderr)
        self.assertEqual(self.cli.stdout, f"animonio {__version__}\n")

    def test_make_render_delivers_a_verified_example_of_a_new_workspace(self) -> None:
        self.assertEqual(self.rendered.returncode, 0, self.rendered.stdout[-4000:])
        for suffix in (".mp4", ".srt", ".vtt", ".png"):
            with self.subTest(suffix=suffix):
                self.assertTrue(self.output.with_suffix(suffix).is_file())
        report = json.loads(self.output.with_suffix(".render.json").read_text(encoding="utf-8"))
        self.assertEqual(report["status"], "succeeded")
        self.assertEqual(report["verification"]["failures"], [])

    def test_worker_runs_the_app_image_built_from_the_checkout(self) -> None:
        self.assertEqual(self.containers["worker"]["Image"], os.environ["ANIMONIO_APP_IMAGE"])

    def test_controller_without_gpu_gets_no_nvidia_toolkit(self) -> None:
        self.assertEqual(self.nvidia_files.returncode, 0, self.nvidia_files.stderr)
        self.assertEqual(self.nvidia_files.stdout, "")
        self.assertEqual(self.packages.returncode, 0, self.packages.stderr)
        self.assertEqual([name for name in self.packages.stdout.split() if "nvidia" in name], [])

    def test_down_removes_the_controller_and_its_volumes(self) -> None:
        self.assertEqual(self.down.returncode, 0, self.down.stdout[-4000:])
        self.assertEqual(self.remaining, [])
