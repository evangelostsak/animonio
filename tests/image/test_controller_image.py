import re
import unittest

import yaml

from tests.image.containers import image, run
from tests.repository import ROOT, TERMINAL_UNITS

LOCAL_HOST = yaml.safe_load(
    (ROOT / "inventories" / "local" / "hosts.yml").read_text(encoding="utf-8")
)["animonio_servers"]["hosts"]["controller"]
PRODUCTION_RELEASE = re.compile(
    r"Install Debian (?P<version>\d+) \((?P<codename>[a-z]+)\) for production"
)

TOOLS = {
    "actionlint": ("-version",),
    "ansible": ("--version",),
    "ansible-lint": ("--version",),
    "docker": ("--version",),
    "git": ("--version",),
    "hadolint": ("--version",),
    "make": ("--version",),
    "mypy": ("--version",),
    "pymarkdown": ("version",),
    "pytest": ("--version",),
    "ruff": ("--version",),
    "shellcheck": ("--version",),
    "ssh": ("-V",),
    "uv": ("--version",),
    "yamllint": ("--version",),
}


class ControllerImageTest(unittest.TestCase):
    image_name: str

    @classmethod
    def setUpClass(cls) -> None:
        cls.image_name = image("ANIMONIO_CONTROLLER_IMAGE")

    def test_every_tool_runs(self) -> None:
        for tool, arguments in TOOLS.items():
            with self.subTest(tool=tool):
                result = run(self.image_name, tool, *arguments)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_base_is_the_debian_release_the_deploy_guide_documents_for_production(self) -> None:
        guide = (ROOT / "docs" / "deployment" / "first-deploy.md").read_text(encoding="utf-8")
        documented = PRODUCTION_RELEASE.search(guide)
        if documented is None:
            self.fail("first-deploy.md names no Debian release for production")
        fields = run(self.image_name, "cat", "/etc/os-release").stdout.splitlines()
        release = {
            key: value.strip('"') for key, _, value in (field.partition("=") for field in fields)
        }
        self.assertEqual(
            (release["ID"], release["VERSION_ID"], release["VERSION_CODENAME"]),
            ("debian", documented["version"], documented["codename"]),
        )

    def test_init_is_systemd(self) -> None:
        init = run(self.image_name, "readlink", "--canonicalize", "/sbin/init")
        self.assertEqual(init.stdout, "/usr/lib/systemd/systemd\n")
        version = run(self.image_name, "systemctl", "--version")
        self.assertTrue(version.stdout.startswith("systemd "))

    def test_no_getty_or_console_setup_touches_the_hosts_terminals(self) -> None:
        result = run(self.image_name, "systemctl", "is-enabled", *TERMINAL_UNITS)
        self.assertEqual(result.stdout.split(), ["masked"] * len(TERMINAL_UNITS))

    def test_docker_matches_the_local_inventory_versions(self) -> None:
        engine = run(self.image_name, "docker", "version", "--format", "{{.Client.Version}}")
        self.assertEqual(engine.stdout.strip(), LOCAL_HOST["docker_version"])
        compose = run(self.image_name, "docker", "compose", "version", "--short")
        self.assertEqual(compose.stdout.strip(), LOCAL_HOST["docker_compose_version"])

    def test_docker_compose_plugin_is_installed(self) -> None:
        result = run(self.image_name, "docker", "compose", "version")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.startswith("Docker Compose version "))

    def test_pinned_ansible_collection_is_installed(self) -> None:
        result = run(self.image_name, "ansible-galaxy", "collection", "list", "community.docker")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout, r"(?m)^community\.docker\s+5\.4\.0\s*$")

    def test_python_is_the_pinned_release(self) -> None:
        result = run(self.image_name, "python", "--version")
        self.assertEqual(result.stdout, "Python 3.12.15\n")
