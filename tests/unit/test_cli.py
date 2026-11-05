import contextlib
import io
import runpy
import sys
import tempfile
import unittest
from importlib.metadata import version
from pathlib import Path
from unittest import mock

from hypothesis import given
from hypothesis import strategies as st

from animonio import __version__, cli
from animonio.spec import schema

RESERVED_ARGUMENTS = {"--", "--help", "--version"}
VALID = """\
format: {width: 1920, height: 1080, fps: 30}
voices:
  narrator: {engine: speech, model: kokoro, voice: af_heart}
scenes:
  - id: intro
    lines:
      - {id: l01, voice: narrator, text: "Hi."}
"""


def run_main(argv: list[str] | None) -> tuple[object, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    code: object
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        try:
            code = cli.main(argv)
        except SystemExit as exit_:
            code = exit_.code
    return code, stdout.getvalue(), stderr.getvalue()


class PackageVersionTest(unittest.TestCase):
    def test_version_matches_distribution_metadata(self) -> None:
        self.assertEqual(__version__, version("animonio"))


class MainTest(unittest.TestCase):
    def test_version_flag_prints_program_and_version(self) -> None:
        code, stdout, stderr = run_main(["--version"])
        self.assertEqual(code, 0)
        self.assertEqual(stdout, f"animonio {__version__}\n")
        self.assertEqual(stderr, "")

    def test_no_arguments_prints_help_and_returns_zero(self) -> None:
        code, stdout, stderr = run_main([])
        self.assertEqual(code, 0)
        self.assertTrue(stdout.startswith("usage: animonio [-h] [--version] COMMAND ...\n"))
        self.assertIn(cli.DESCRIPTION, stdout)
        self.assertEqual(stderr, "")

    def test_help_flag_prints_help_and_exits_zero(self) -> None:
        code, stdout, _ = run_main(["--help"])
        self.assertEqual(code, 0)
        self.assertIn(cli.DESCRIPTION, stdout)
        self.assertIn("--version", stdout)

    def test_help_lists_every_command_with_its_purpose(self) -> None:
        _, stdout, _ = run_main(["--help"])
        self.assertIn("validate  check a project file and report every error with its path", stdout)
        self.assertIn("schema    write the JSON Schema of the project file format", stdout)

    def test_command_help_describes_its_arguments(self) -> None:
        _, validate, _ = run_main(["validate", "--help"])
        _, schema, _ = run_main(["schema", "--help"])
        self.assertTrue(validate.startswith("usage: animonio validate [-h] project\n"))
        self.assertIn("project     the project file", validate)
        self.assertTrue(schema.startswith("usage: animonio schema [-h] --output OUTPUT\n"))
        self.assertIn("--output OUTPUT  the schema file to write", schema)

    def test_abbreviated_option_is_rejected(self) -> None:
        code, _, stderr = run_main(["--vers"])
        self.assertEqual(code, 2)
        self.assertIn("unrecognized arguments: --vers", stderr)

    def test_none_argv_reads_process_arguments(self) -> None:
        with mock.patch.object(sys, "argv", ["animonio", "--version"]):
            code, stdout, _ = run_main(None)
        self.assertEqual(code, 0)
        self.assertEqual(stdout, f"animonio {__version__}\n")

    @given(
        st.text(min_size=1).filter(
            lambda arg: arg not in RESERVED_ARGUMENTS and not arg.startswith("-h")
        )
    )
    def test_any_other_argument_is_a_usage_error(self, argument: str) -> None:
        code, stdout, stderr = run_main([argument])
        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertTrue(stderr.startswith("usage: animonio"))


class ValidateTest(unittest.TestCase):
    directory: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)

    def project(self, text: str) -> Path:
        path = self.directory / "project.yml"
        path.write_text(text, encoding="utf-8")
        return path

    def test_a_valid_project_is_reported_valid(self) -> None:
        path = self.project(VALID)
        code, stdout, stderr = run_main(["validate", str(path)])
        self.assertEqual((code, stdout, stderr), (0, f"{path}: valid\n", ""))

    def test_an_invalid_project_prints_its_problem_and_returns_one(self) -> None:
        path = self.project(VALID.replace("fps: 30", "fps: 0"))
        code, stdout, stderr = run_main(["validate", str(path)])
        self.assertEqual((code, stdout), (1, ""))
        self.assertEqual(
            stderr, f"{path}: format.fps: Input should be greater than or equal to 1\n"
        )

    def test_every_problem_is_printed_on_its_own_line(self) -> None:
        document = VALID.replace("voice: narrator, text", "voice: host, text")
        path = self.project(document + "  - id: intro\n    min_duration: 1\n")
        _, _, stderr = run_main(["validate", str(path)])
        self.assertEqual(
            [line.removeprefix(f"{path}: ") for line in stderr.splitlines()],
            [
                "scenes[0].lines[0].voice: unknown voice 'host', expected one of: narrator",
                "scenes[1].id: scene id 'intro' is already used at scenes[0].id",
            ],
        )
        self.assertTrue(all(line.startswith(f"{path}: ") for line in stderr.splitlines()))

    def test_a_missing_project_file_is_reported(self) -> None:
        path = self.directory / "missing.yml"
        code, _, stderr = run_main(["validate", str(path)])
        self.assertEqual(
            (code, stderr), (1, f"{path}: cannot be read: No such file or directory\n")
        )

    def test_validate_needs_a_project(self) -> None:
        code, _, stderr = run_main(["validate"])
        self.assertEqual(code, 2)
        self.assertIn("the following arguments are required: project", stderr)


class SchemaCommandTest(unittest.TestCase):
    def test_schema_writes_the_project_schema_to_the_output(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "project.schema.json"
            code, stdout, _ = run_main(["schema", "--output", str(output)])
            self.assertEqual((code, stdout), (0, ""))
            self.assertEqual(output.read_text(encoding="utf-8"), schema.render())

    def test_schema_needs_an_output_and_rejects_abbreviations(self) -> None:
        for argv in (["schema"], ["schema", "--out", "x.json"]):
            with self.subTest(argv=argv):
                code, _, stderr = run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn("the following arguments are required: --output", stderr)


class ParserTest(unittest.TestCase):
    def test_parser_identity(self) -> None:
        parser = cli.build_parser()
        self.assertEqual(parser.prog, "animonio")
        self.assertEqual(parser.description, cli.DESCRIPTION)
        self.assertIsInstance(parser.allow_abbrev, bool)
        self.assertFalse(parser.allow_abbrev)


class ModuleEntryPointTest(unittest.TestCase):
    def test_python_dash_m_exits_with_main_return_code(self) -> None:
        stdout = io.StringIO()
        with (
            mock.patch.object(sys, "argv", ["animonio"]),
            contextlib.redirect_stdout(stdout),
            self.assertRaises(SystemExit) as raised,
        ):
            runpy.run_module("animonio", run_name="__main__")
        self.assertEqual(raised.exception.code, 0)
        self.assertIn(cli.DESCRIPTION, stdout.getvalue())
