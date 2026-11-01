import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.lint.test_makefile import targets
from tests.repository import ROOT


def make(*arguments: str, directory: Path = ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["make", "--no-print-directory", *arguments],
        cwd=directory,
        capture_output=True,
        check=False,
        text=True,
    )


class MakefileBehaviourTest(unittest.TestCase):
    def test_help_lists_every_target_with_its_description(self) -> None:
        result = make("help")
        self.assertEqual(result.returncode, 0)
        listed = {line.split()[0] for line in result.stdout.splitlines() if line.strip()}
        self.assertEqual(listed, set(targets()))

    def test_running_make_without_a_goal_prints_help(self) -> None:
        self.assertEqual(make().stdout, make("help").stdout)

    def test_test_runs_lint_then_unit_then_integration(self) -> None:
        result = make("--dry-run", "test")
        self.assertEqual(result.returncode, 0)
        suites = [
            line.split("pytest tests/")[1].split()[0]
            for line in result.stdout.splitlines()
            if "pytest tests/" in line
        ]
        self.assertEqual(suites, ["lint", "unit", "integration"])

    def test_test_pattern_variable_limits_the_collected_files(self) -> None:
        result = make("--dry-run", "test-unit", "ANIMONIO_TEST_PATTERN=test_cli.py")
        self.assertIn("-o python_files='test_cli.py'", result.stdout)

    def test_deploy_without_inventory_fails_naming_it(self) -> None:
        result = make("deploy")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("INVENTORY is required: run 'make deploy INVENTORY=<value>'", result.stderr)

    def test_deploy_checks_the_inventory_then_runs_the_playbook_in_the_controller(self) -> None:
        result = make(
            "--dry-run",
            "deploy",
            "INVENTORY=inventories/production",
            "VAULT_PASSWORD_FILE=/run/vault-password",
            "SSH_AUTH_SOCK=/run/agent.sock",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        commands = [line for line in result.stdout.splitlines() if line.startswith("docker run")]
        self.assertEqual(len(commands), 2)
        check, playbook = commands
        self.assertIn("--entrypoint ansible-inventory", check)
        self.assertIn("--entrypoint ansible-playbook", playbook)
        self.assertTrue(playbook.endswith("--inventory inventories/production  playbook.yml"))
        for command in commands:
            self.assertIn(f"--volume {ROOT}:/workspace:ro", command)
            self.assertIn("--volume /run/vault-password:/run/secrets/vault-password:ro", command)
        self.assertIn("--volume /run/agent.sock:/run/ssh-agent.sock", playbook)
        self.assertNotIn("ssh-agent", check)

    def test_deploy_check_runs_in_check_and_diff_mode(self) -> None:
        result = make(
            "--dry-run",
            "deploy-check",
            "INVENTORY=inventories/production",
            "VAULT_PASSWORD_FILE=/run/vault-password",
            "SSH_AUTH_SOCK=/run/agent.sock",
        )
        self.assertTrue(
            result.stdout.rstrip().endswith(
                "--inventory inventories/production --check --diff playbook.yml"
            )
        )

    def test_deploy_tags_limit_the_playbook_to_the_named_roles(self) -> None:
        result = make(
            "--dry-run",
            "deploy",
            "INVENTORY=inventories/production",
            "VAULT_PASSWORD_FILE=/run/vault-password",
            "SSH_AUTH_SOCK=/run/agent.sock",
            "TAGS=animonio",
        )
        self.assertTrue(
            result.stdout.rstrip().endswith(
                "--inventory inventories/production --tags animonio playbook.yml"
            )
        )

    def test_install_puts_the_pinned_collections_where_ansible_lint_looks(self) -> None:
        collections = f"ANSIBLE_COLLECTIONS_PATH={ROOT}/build/ansible/collections"
        install = make("--dry-run", "install").stdout
        lint = make("--dry-run", "lint-ansible").stdout
        self.assertIn(f"{collections} uv run --frozen ansible-galaxy collection install", install)
        self.assertIn("--requirements-file requirements.yml", install)
        self.assertIn(f"--collections-path {ROOT}/build/ansible/collections", install)
        self.assertIn(f"{collections} uv run --frozen ansible-lint --offline", lint)

    def test_vault_encrypt_without_file_fails_naming_it(self) -> None:
        result = make("vault-encrypt")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("FILE is required: run 'make vault-encrypt FILE=<value>'", result.stderr)

    def test_inventory_new_without_name_fails_naming_it(self) -> None:
        result = make("inventory-new")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("NAME is required: run 'make inventory-new NAME=<value>'", result.stderr)

    def test_inventory_new_scaffolds_under_inventories_from_the_schema(self) -> None:
        result = make("--dry-run", "inventory-new", "NAME=staging")
        self.assertTrue(
            result.stdout.rstrip().endswith(
                "python -m animonio.inventory new --schema inventories/schema.yml"
                " --inventory inventories/staging"
            )
        )

    def test_missing_required_variable_fails_naming_it(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            probe = Path(directory) / "Makefile"
            probe.write_text(
                f"include {ROOT / 'Makefile'}\nprobe:\n\t$(call require_var,TARGET_PATH)\n",
                encoding="utf-8",
            )
            missing = make("-f", str(probe), "probe", directory=Path(directory))
            supplied = make("-f", str(probe), "probe", "TARGET_PATH=x", directory=Path(directory))
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn(
            "TARGET_PATH is required: run 'make probe TARGET_PATH=<value>'", missing.stderr
        )
        self.assertEqual(supplied.returncode, 0)

    def test_missing_tool_fails_with_an_install_hint(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            shutil.copy(ROOT / "Makefile", directory)
            result = make("lint-python", directory=Path(directory))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ruff is missing from .venv: run 'make install'", result.stderr)
