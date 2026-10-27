import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.repository import ROOT

INVENTORY = """animonio_servers:
  hosts:
    controller:
      ansible_connection: local
      ansible_python_interpreter: /opt/venv/bin/python
"""


def make(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["make", "--no-print-directory", *arguments],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )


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
        secret.write_text("vault_probe: secret\n", encoding="utf-8")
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

    def test_deploy_runs_the_playbook_inside_the_controller(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".sock") as agent:
            result = make(
                "deploy",
                f"INVENTORY={self.inventory}",
                f"VAULT_PASSWORD_FILE={self.password}",
                f"SSH_AUTH_SOCK={agent.name}",
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(
            result.stdout, r"controller\s+: ok=2\s+changed=0\s+unreachable=0\s+failed=0"
        )
