import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.image.containers import image
from tests.repository import ROOT

INVENTORY = """animonio_servers:
  hosts:
    controller:
      ansible_connection: local
      ansible_become: false
      ansible_python_interpreter: /opt/venv/bin/python
      docker_version: "29.9.2"
      docker_compose_version: "5.6.1"
      docker_log_max_size: 10m
      docker_log_max_file: 5
      animonio_image_repository: animonio/app
      animonio_image_source: load
      animonio_image_archive: /workspace/build/images/app.tar
"""


def make(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["make", "--no-print-directory", *arguments],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )


def local_stack(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--volume",
            f"{ROOT}:/workspace:ro",
            "--workdir",
            "/workspace",
            "--entrypoint",
            "ansible-playbook",
            image("ANIMONIO_CONTROLLER_IMAGE"),
            "--inventory",
            "inventories/local",
            "--tags",
            "animonio",
            *arguments,
            "playbook.yml",
        ],
        capture_output=True,
        check=False,
        text=True,
    )


class AnimonioRoleVersionTest(unittest.TestCase):
    def test_local_stack_without_a_version_is_refused(self) -> None:
        result = local_stack()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing required arguments: animonio_version", result.stdout)

    def test_latest_version_is_refused(self) -> None:
        result = local_stack("--extra-vars", "animonio_version=latest")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("animonio_version=latest is not a fixed release version", result.stdout)


class ControllerAnsibleTest(unittest.TestCase):
    workspace: tempfile.TemporaryDirectory[str]
    inventory: str
    password: Path

    @classmethod
    def setUpClass(cls) -> None:
        (ROOT / "build").mkdir(exist_ok=True)
        cls.workspace = tempfile.TemporaryDirectory(dir=ROOT / "build")
        root = Path(cls.workspace.name)
        cls.inventory = root.relative_to(ROOT).as_posix()
        cls.password = root / "vault-password"
        cls.password.write_text("correct horse battery staple\n", encoding="utf-8")
        (root / "hosts.yml").write_text(INVENTORY, encoding="utf-8")
        group_vars = root / "group_vars" / "animonio_servers"
        group_vars.mkdir(parents=True)
        secret = group_vars / "vault.yml"
        secret.write_text("animonio_gpu: false\n", encoding="utf-8")
        subprocess.run(
            [
                str(Path(sys.executable).parent / "ansible-vault"),
                "encrypt",
                "--vault-password-file",
                str(cls.password),
                str(secret),
            ],
            capture_output=True,
            check=True,
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.workspace.cleanup()

    def test_inventory_check_reads_a_vault_encrypted_inventory(self) -> None:
        result = make(
            "inventory-check", f"INVENTORY={self.inventory}", f"VAULT_PASSWORD_FILE={self.password}"
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_every_committed_inventory_passes_the_check(self) -> None:
        for inventory in sorted(path for path in (ROOT / "inventories").iterdir() if path.is_dir()):
            with self.subTest(inventory=inventory.name):
                result = make(
                    "inventory-check",
                    f"INVENTORY=inventories/{inventory.name}",
                    f"VAULT_PASSWORD_FILE={self.password}",
                )
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_inventory_check_rejects_a_schema_violation(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / "build") as directory:
            hosts = Path(directory) / "hosts.yml"
            hosts.write_text(INVENTORY + "      colour: red\n", encoding="utf-8")
            result = make(
                "inventory-check",
                f"INVENTORY={Path(directory).relative_to(ROOT).as_posix()}",
                f"VAULT_PASSWORD_FILE={self.password}",
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("controller: colour is not declared in the inventory schema", result.stderr)
        self.assertIn("controller: animonio_gpu is required for local hosts", result.stderr)

    def test_vault_encrypt_encrypts_in_place_and_keeps_the_owner(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / "build") as directory:
            secret = Path(directory) / "vault.yml"
            secret.write_text("animonio_gpu: false\n", encoding="utf-8")
            result = make(
                "vault-encrypt",
                f"FILE={secret.relative_to(ROOT).as_posix()}",
                f"VAULT_PASSWORD_FILE={self.password}",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(secret.read_text(encoding="utf-8").startswith("$ANSIBLE_VAULT;"))
            self.assertEqual(secret.stat().st_uid, os.getuid())

    def test_inventory_check_rejects_a_wrong_vault_password(self) -> None:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt") as wrong:
            wrong.write("wrong\n")
            wrong.flush()
            result = make(
                "inventory-check",
                f"INVENTORY={self.inventory}",
                f"VAULT_PASSWORD_FILE={wrong.name}",
            )
        self.assertNotEqual(result.returncode, 0)
