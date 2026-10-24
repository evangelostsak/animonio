import contextlib
import io
import runpy
import sys
import unittest
from importlib.metadata import version
from unittest import mock

from hypothesis import given
from hypothesis import strategies as st

from animonio import __version__, cli

RESERVED_ARGUMENTS = {"--", "--help", "--version"}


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
        self.assertTrue(stdout.startswith("usage: animonio [-h] [--version]\n"))
        self.assertIn(cli.DESCRIPTION, stdout)
        self.assertEqual(stderr, "")

    def test_help_flag_prints_help_and_exits_zero(self) -> None:
        code, stdout, _ = run_main(["--help"])
        self.assertEqual(code, 0)
        self.assertIn(cli.DESCRIPTION, stdout)
        self.assertIn("--version", stdout)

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
