import os
import re
import subprocess
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from animonio.maintenance.workspace import DUMMIES
from tests.repository import ROOT, VENDORED, relative, repository_files

CONVENTIONS = ROOT / "docs" / "contributing" / "conventions.md"
ROOT_ENTRY = re.compile(r"^\| `(?P<entry>[^`]+)` \|", re.MULTILINE)
KEBAB = r"[a-z0-9]+(?:-[a-z0-9]+)*"
SNAKE = r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*"
KEBAB_DIRECTORY = re.compile(
    rf"^(?:\.github|ISSUE_TEMPLATE|\.claude|group_vars|host_vars|{KEBAB})$"
)
SNAKE_DIRECTORY = re.compile(rf"^{SNAKE}$")
FILE_RULES = {
    ".md": re.compile(rf"^(?:README|{KEBAB})\.md$"),
    ".py": re.compile(rf"^(?:__init__|__main__|{SNAKE})\.py$"),
    ".yml": re.compile(rf"^\.?{KEBAB}\.yml$"),
    ".sh": re.compile(rf"^{KEBAB}\.sh$"),
}
OTHER_FILE = re.compile(rf"^\.?{KEBAB}(?:\.[a-z0-9]+)*$")
NAME_EXCEPTIONS = {
    "AGENTS.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "Dockerfile",
    "LICENSE",
    "Makefile",
    "PULL_REQUEST.md",
    "README.md",
    "SECURITY.md",
    "SOURCE.md",
    "THIRD_PARTY.md",
    ".pre-commit-config.yaml",
    "argument_specs.yml",
    "py.typed",
}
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
DIRECTORY_LIMIT = 12
DIRECTORY_LIMIT_EXEMPT = {ROOT}
PYTHON_PACKAGE_ROOTS = (ROOT / "src", ROOT / "tests")
FENCE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
BRANCH = re.compile(
    r"^(main|(feature|fix|chore|documentation|agent)/[a-z0-9]+(-[a-z0-9]+)*|dependabot/.+)$"
)


def current_branch() -> str:
    head_ref = os.environ.get("GITHUB_HEAD_REF")
    if head_ref:
        return head_ref
    return subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=ROOT,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.strip()


def documented_root_entries() -> set[str]:
    table = CONVENTIONS.read_text(encoding="utf-8").split("## Names")[0]
    return {match.group("entry").rstrip("/") for match in ROOT_ENTRY.finditer(table)}


def directories() -> set[Path]:
    found: set[Path] = set()
    for path in repository_files():
        found.update(parent for parent in path.parents if ROOT in parent.parents)
    return found


def tracked_but_ignored(repository: Path) -> list[str]:
    listing = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--ignored", "--exclude-standard"],
        cwd=repository,
        capture_output=True,
        check=True,
        text=True,
    ).stdout
    return [name for name in listing.split("\0") if name]


def is_text(path: Path) -> bool:
    return path not in VENDORED and b"\0" not in path.read_bytes()


def name_rule(path: Path) -> re.Pattern[str]:
    if path.suffix in FILE_RULES:
        return FILE_RULES[path.suffix]
    return OTHER_FILE


class BranchNameTest(unittest.TestCase):
    def test_branch_uses_an_allowed_prefix_and_kebab_case_topic(self) -> None:
        branch = current_branch()
        if branch == "HEAD":
            self.skipTest("detached HEAD outside a pull request has no branch name")
        self.assertRegex(branch, BRANCH)


class RootLayoutTest(unittest.TestCase):
    def test_root_holds_only_documented_entries(self) -> None:
        entries = {path.relative_to(ROOT).parts[0] for path in repository_files()}
        self.assertEqual(sorted(entries - documented_root_entries()), [])


class NameTest(unittest.TestCase):
    def test_directories_follow_their_naming_rule(self) -> None:
        offenders = []
        for directory in directories():
            in_python_tree = any(
                root in (directory, *directory.parents) for root in PYTHON_PACKAGE_ROOTS
            )
            rule = (
                SNAKE_DIRECTORY
                if in_python_tree and directory not in PYTHON_PACKAGE_ROOTS
                else KEBAB_DIRECTORY
            )
            if not rule.match(directory.name):
                offenders.append(relative(directory))
        self.assertEqual(sorted(offenders), [])

    def test_files_follow_their_naming_rule(self) -> None:
        offenders = [
            relative(path)
            for path in repository_files()
            if path.name not in NAME_EXCEPTIONS and not name_rule(path).match(path.name)
        ]
        self.assertEqual(offenders, [])

    def test_yaml_files_use_the_yml_extension(self) -> None:
        offenders = [
            relative(path)
            for path in repository_files()
            if path.suffix == ".yaml" and path.name not in NAME_EXCEPTIONS
        ]
        self.assertEqual(offenders, [])


class DirectoryTest(unittest.TestCase):
    def test_directories_stay_within_the_entry_limit(self) -> None:
        counts = Counter(path.parent for path in repository_files())
        for directory in directories():
            counts[directory.parent] += 1
        crowded = sorted(
            f"{relative(directory) or '.'}: {count}"
            for directory, count in counts.items()
            if count > DIRECTORY_LIMIT and directory not in DIRECTORY_LIMIT_EXEMPT
        )
        self.assertEqual(crowded, [])

    def test_characters_and_environments_hold_only_what_a_new_workspace_gets(self) -> None:
        strange = [
            relative(path)
            for path in repository_files()
            if relative(path).startswith(("characters/", "environments/"))
            and not relative(path).startswith(tuple(f"{name}/" for name in DUMMIES))
        ]
        self.assertEqual(strange, [])


class IgnoredFileTest(unittest.TestCase):
    def repository(self, files: dict[str, str]) -> Path:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        repository = Path(workspace.name)
        for name, text in files.items():
            path = repository / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        for command in (("init", "--quiet"), ("add", "--all")):
            subprocess.run(["git", *command], cwd=repository, capture_output=True, check=True)
        return repository

    def test_a_tracked_file_that_a_gitignore_ignores_is_found(self) -> None:
        repository = self.repository({"max/model.glb": "", "max/notes é.txt": "", "ann.txt": ""})
        (repository / "max" / ".gitignore").write_text("*\n!.gitignore\n", encoding="utf-8")
        self.assertEqual(tracked_but_ignored(repository), ["max/model.glb", "max/notes é.txt"])

    def test_untracked_ignored_and_tracked_public_files_are_not_found(self) -> None:
        repository = self.repository(
            {
                "max/.gitignore": "*\n!.gitignore\n!dummy/\n!dummy/**\n",
                "max/model.glb": "",
                "max/dummy/model.glb": "",
                "ann.txt": "",
            }
        )
        self.assertEqual(tracked_but_ignored(repository), [])

    def test_git_tracks_no_file_that_a_gitignore_ignores(self) -> None:
        self.assertEqual(tracked_but_ignored(ROOT), [])


class MirrorTest(unittest.TestCase):
    sources = ROOT / "src" / "animonio"
    unit_tests = ROOT / "tests" / "unit"

    def test_every_source_module_has_a_unit_test_module(self) -> None:
        missing = [
            relative(module)
            for module in repository_files()
            if module.suffix == ".py"
            and self.sources in module.parents
            and not module.name.startswith("__")
            and not (
                self.unit_tests / module.parent.relative_to(self.sources) / f"test_{module.name}"
            ).is_file()
        ]
        self.assertEqual(missing, [])

    def test_every_unit_test_module_mirrors_a_source_module(self) -> None:
        orphans = [
            relative(test)
            for test in repository_files()
            if test.name.startswith("test_")
            and self.unit_tests in test.parents
            and not (
                self.sources
                / test.parent.relative_to(self.unit_tests)
                / test.name.removeprefix("test_")
            ).is_file()
        ]
        self.assertEqual(orphans, [])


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


class TextFileTest(unittest.TestCase):
    def test_text_files_are_utf8_with_lf_and_one_final_newline(self) -> None:
        offenders = []
        for path in repository_files():
            if not is_text(path):
                continue
            text = path.read_bytes().decode("utf-8")
            if "\r" in text or (text and (not text.endswith("\n") or text.endswith("\n\n"))):
                offenders.append(relative(path))
        self.assertEqual(offenders, [])

    def test_lines_have_no_trailing_whitespace(self) -> None:
        offenders = [
            relative(path)
            for path in repository_files()
            if is_text(path)
            and any(line != line.rstrip() for line in path.read_text(encoding="utf-8").splitlines())
        ]
        self.assertEqual(offenders, [])

    def test_only_the_makefile_uses_tabs(self) -> None:
        offenders = [
            relative(path)
            for path in repository_files()
            if path.name != "Makefile"
            and is_text(path)
            and "\t" in path.read_text(encoding="utf-8")
        ]
        self.assertEqual(offenders, [])

    def test_markdown_starts_with_its_only_level_one_heading(self) -> None:
        offenders = []
        for path in repository_files():
            if path.suffix != ".md":
                continue
            text = FENCE.sub("", path.read_text(encoding="utf-8"))
            headings = [line for line in text.splitlines() if line.startswith(("# ", "<h1"))]
            if not text.startswith(("# ", "<h1")) or len(headings) != 1:
                offenders.append(relative(path))
        self.assertEqual(offenders, [])
