import unittest

from tests.repository import ROOT, relative

TESTS = ROOT / "tests"
SUITES = {
    "deploy",
    "e2e",
    "external",
    "image",
    "integration",
    "lint",
    "performance",
    "speech",
    "unit",
}


class TestsLayoutTest(unittest.TestCase):
    def test_suite_directories_are_exactly_the_known_suites(self) -> None:
        directories = {
            path.name for path in TESTS.iterdir() if path.is_dir() and path.name != "__pycache__"
        }
        self.assertEqual(directories, SUITES)

    def test_every_suite_has_a_readme_and_package_marker(self) -> None:
        for suite in sorted(SUITES):
            with self.subTest(suite=suite):
                self.assertTrue((TESTS / suite / "README.md").is_file())
                self.assertTrue((TESTS / suite / "__init__.py").is_file())

    def test_every_test_package_directory_has_a_package_marker(self) -> None:
        missing = sorted(
            relative(path.parent)
            for path in TESTS.rglob("test_*.py")
            if not (path.parent / "__init__.py").is_file()
        )
        self.assertEqual(missing, [])

    def test_tests_root_holds_only_the_shared_modules(self) -> None:
        files = {path.name for path in TESTS.iterdir() if path.is_file()}
        self.assertEqual(files, {"__init__.py", "conftest.py", "repository.py"})
