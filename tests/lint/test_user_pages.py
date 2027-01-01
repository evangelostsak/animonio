import argparse
import re
import unittest
from collections.abc import Iterator

from animonio.cli import build_parser
from tests.lint.test_docs import reference_sections
from tests.lint.test_makefile import MAKEFILE, targets
from tests.repository import ROOT, files_with_suffix

COMMANDS = ROOT / "docs" / "commands.md"
START = ROOT / "docs" / "guides" / "start"
TARGET_SECTIONS = (
    "Films and Their Material",
    "Your Computer",
    "Your Servers",
    "Changing Animonio Itself",
)
NAMED = re.compile(r"^\| `([^`]+)` \|([^|]*)\|", re.MULTILINE)
VARIABLES = re.compile(r"\(((?:optional )?[A-Z_]+(?:, (?:optional )?[A-Z_]+)*)\)$")
SHELL = re.compile(r"^```bash\n(.*?)^```", re.MULTILINE | re.DOTALL)
MESSAGE = re.compile(r"^```text\n(.*?)\n```", re.MULTILINE | re.DOTALL)
FILLED = {
    "$(1)": "WORKSPACE",
    "$(CACHE_NAME)": "animonio-cache",
    "$(WORKSPACE_FORMAT)": "1",
    "{stage.name}": "speak",
}
FOREIGN = (
    "permission denied while trying to connect to the docker API",
    "failed to connect to the docker API",
    "no space left on device",
    'service "controller" is not running',
    "expected ',' or '}', but got ':'",
)


def named(section: str) -> dict[str, str]:
    return dict(NAMED.findall(reference_sections(COMMANDS)[section]))


def parsers(
    parser: argparse.ArgumentParser, name: str
) -> Iterator[tuple[str, argparse.ArgumentParser]]:
    groups = [
        action for action in parser._actions if isinstance(action, argparse._SubParsersAction)
    ]
    if not groups:
        yield name, parser
    for group in groups:
        for child, found in group.choices.items():
            yield from parsers(found, f"{name} {child}")


def options(parser: argparse.ArgumentParser) -> set[str]:
    return {
        option
        for action in parser._actions
        for option in action.option_strings
        if option.startswith("--")
    }


class CommandsPageTest(unittest.TestCase):
    def test_it_lists_every_target_with_the_variables_that_its_help_names(self) -> None:
        listed = {name: row for title in TARGET_SECTIONS for name, row in named(title).items()}
        self.assertEqual(sorted(listed), sorted(targets()))
        for name, rest in targets().items():
            found = VARIABLES.search(rest)
            if found is not None:
                with self.subTest(target=name):
                    needed = found[1].replace("optional ", "").split(", ")
                    self.assertEqual(re.findall(r"`(\w+)`", listed[name]), needed)

    def test_it_lists_every_animonio_command_and_every_option(self) -> None:
        parser = build_parser()
        found = dict(parsers(parser, "animonio"))
        self.assertEqual(sorted(named("Animonio Commands")), sorted(found))
        taken = options(parser).union(*(options(child) for child in found.values()))
        self.assertEqual(sorted(named("Options of Animonio Commands")), sorted(taken))


class StartPagesTest(unittest.TestCase):
    def test_the_readme_makes_a_film_with_the_commands_of_the_quick_start(self) -> None:
        shown = SHELL.findall((ROOT / "README.md").read_text(encoding="utf-8"))
        quick = SHELL.findall((START / "quick-start.md").read_text(encoding="utf-8"))
        self.assertEqual(shown, quick[1:])

    def test_every_message_of_the_problems_is_one_that_animonio_prints(self) -> None:
        sources = [path for path in files_with_suffix(".py") if ROOT / "src" in path.parents]
        code = "\n".join(path.read_text(encoding="utf-8") for path in sources)
        printed = MAKEFILE + re.sub(r'"\n\s+f?"', "", code)
        for written, value in FILLED.items():
            printed = printed.replace(written, value)
        messages = MESSAGE.findall((START / "problems.md").read_text(encoding="utf-8"))
        self.assertTrue(messages)
        for message in messages:
            if any(foreign in message for foreign in FOREIGN):
                continue
            parts = [part.strip(" ;,'") for part in re.split(r"<[^>]+>|: ", message)]
            with self.subTest(message=message):
                self.assertEqual([part for part in parts if part not in printed], [])
