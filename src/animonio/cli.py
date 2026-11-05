from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from animonio import __version__, textfile
from animonio.character import sheet
from animonio.character.errors import CharacterError
from animonio.character.freeze import freeze
from animonio.character.load import load as load_character
from animonio.spec import schema
from animonio.spec.load import load
from animonio.spec.problems import SpecError

if TYPE_CHECKING:
    from collections.abc import Sequence

DESCRIPTION = "Render animated videos with text-to-speech narration from a project file."


def strict(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    parser.allow_abbrev = False  # pragma: no mutate
    return parser


def add_character_commands(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    character = commands.add_parser("character", help="validate, review, and freeze characters")
    actions = character.add_subparsers(dest="action", metavar="ACTION", required=True)
    validate = strict(
        actions.add_parser("validate", help="check a character against the character contract")
    )
    review = strict(
        actions.add_parser(
            "sheet", help="write a contact sheet of every mouth, eye state, pose, and brow"
        )
    )
    store = strict(actions.add_parser("freeze", help="store the next immutable character version"))
    for parser in (validate, review, store):
        parser.add_argument(
            "--characters",
            type=Path,
            required=True,
            metavar="DIR",
            help="the directory that holds the characters",
        )
        parser.add_argument("id", metavar="ID", help="the character id")
    review.add_argument(
        "--output", type=Path, required=True, metavar="FILE", help="the SVG file to write"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="animonio", description=DESCRIPTION, allow_abbrev=False)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    validate = commands.add_parser(
        "validate", help="check a project file and report every error with its path"
    )
    validate.add_argument("project", type=Path, help="the project file")
    export = strict(
        commands.add_parser("schema", help="write the JSON Schema of the project file format")
    )
    export.add_argument("--output", type=Path, required=True, help="the schema file to write")
    add_character_commands(commands)
    return parser


def validate(project: Path) -> int:
    try:
        load(project)
    except SpecError as error:
        sys.stderr.writelines(f"{project}: {problem}\n" for problem in error.problems)
        return 1
    sys.stdout.write(f"{project}: valid\n")
    return 0


def character(arguments: argparse.Namespace) -> int:
    try:
        found = load_character(arguments.characters, arguments.id)
    except CharacterError as error:
        sys.stderr.writelines(f"{problem}\n" for problem in error.problems)
        return 1
    if arguments.action == "sheet":
        textfile.write(arguments.output, sheet.render(found))
    elif arguments.action == "freeze":
        version = freeze(found)
        sys.stdout.write(f"{version}: frozen as {found.id}@{version.name}\n")
    else:
        sys.stdout.write(f"{found.directory}: valid\n")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    arguments = parser.parse_args(argv)
    if arguments.command == "validate":
        return validate(arguments.project)
    if arguments.command == "schema":
        textfile.write(arguments.output, schema.render())
        return 0
    if arguments.command == "character":
        return character(arguments)
    parser.print_help()
    return 0
