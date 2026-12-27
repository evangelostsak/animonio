import contextlib
import io
import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from animonio.maintenance.inventory import cli
from animonio.maintenance.inventory.schema import MARKER

SCHEMA_YAML = (
    "variables:\n"
    "  ansible_connection:\n"
    "    type: str\n    description: Connection.\n    required_for: [local, ssh]\n"
    "    secret: false\n"
)


def run(argv: list[str], stdin: str) -> tuple[object, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    code: object
    with (
        mock.patch.object(sys, "stdin", io.StringIO(stdin)),
        contextlib.redirect_stdout(stdout),
        contextlib.redirect_stderr(stderr),
    ):
        try:
            code = cli.main(argv)
        except SystemExit as exit_:
            code = exit_.code
    return code, stdout.getvalue(), stderr.getvalue()


class CliTest(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = tempfile.TemporaryDirectory()
        self.root = Path(self.workspace.name)
        self.schema = self.root / "schema.yml"
        self.schema.write_text(SCHEMA_YAML, encoding="utf-8")
        self.inventory = self.root / "inventory"

    def tearDown(self) -> None:
        self.workspace.cleanup()

    def arguments(self, command: str) -> list[str]:
        return [command, "--schema", str(self.schema), "--inventory", str(self.inventory)]

    def test_check_passes_a_valid_listing(self) -> None:
        self.inventory.mkdir()
        listing = json.dumps({"_meta": {"hostvars": {"a": {"ansible_connection": "local"}}}})
        self.assertEqual(run(self.arguments("check"), listing), (0, "", ""))

    def test_check_reports_every_error_with_the_inventory_and_fails(self) -> None:
        self.inventory.mkdir()
        listing = json.dumps({"_meta": {"hostvars": {"a": {}, "b": {}}}})
        code, stdout, stderr = run(self.arguments("check"), listing)
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(
            stderr,
            f"{self.inventory}: a: ansible_connection is required\n"
            f"{self.inventory}: b: ansible_connection is required\n",
        )

    def test_new_scaffolds_the_inventory_and_explains_the_next_step(self) -> None:
        code, stdout, stderr = run(self.arguments("new"), "")
        self.assertEqual(code, 0)
        self.assertEqual(
            stdout, f"{self.inventory}: replace every {MARKER}, then encrypt vault.yml\n"
        )
        self.assertEqual(stderr, "")
        self.assertTrue((self.inventory / "hosts.yml").is_file())

    def test_command_and_both_paths_are_required(self) -> None:
        self.assertEqual(run([], "")[0], 2)
        self.assertEqual(run(["check", "--schema", str(self.schema)], "")[0], 2)
        self.assertEqual(run(["new", "--inventory", str(self.inventory)], "")[0], 2)

    def test_subcommands_reject_abbreviated_options(self) -> None:
        for command in ("check", "new"):
            with self.subTest(command=command):
                code, _, stderr = run([command, "--schema", str(self.schema), "--inv", "x"], "")
                self.assertEqual(code, 2)
                self.assertIn("the following arguments are required: --inventory", stderr)

    def test_abbreviated_options_are_rejected(self) -> None:
        code, _, stderr = run(["check", "--sch", str(self.schema), "--inv", "x"], "")
        self.assertEqual(code, 2)
        self.assertIn("--schema", stderr)

    def test_parser_identity(self) -> None:
        parser = cli.build_parser()
        self.assertEqual(parser.prog, "python -m animonio.maintenance.inventory")
        self.assertIsInstance(parser.allow_abbrev, bool)
        self.assertFalse(parser.allow_abbrev)

    def test_python_dash_m_runs_the_cli(self) -> None:
        with (
            mock.patch.object(sys, "argv", ["inventory", *self.arguments("new")]),
            contextlib.redirect_stdout(io.StringIO()),
            self.assertRaises(SystemExit) as raised,
        ):
            runpy.run_module("animonio.maintenance.inventory", run_name="__main__")
        self.assertEqual(raised.exception.code, 0)
        self.assertTrue((self.inventory / "hosts.yml").is_file())
