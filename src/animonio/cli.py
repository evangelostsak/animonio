from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from animonio import __version__, textfile
from animonio.spec import schema
from animonio.spec.load import ProjectError, load

if TYPE_CHECKING:
    from collections.abc import Sequence

DESCRIPTION = "Render animated videos with text-to-speech narration from a project file."


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="animonio", description=DESCRIPTION, allow_abbrev=False)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    validate = commands.add_parser(
        "validate", help="check a project file and report every error with its path"
    )
    validate.add_argument("project", type=Path, help="the project file")
    export = commands.add_parser("schema", help="write the JSON Schema of the project file format")
    export.allow_abbrev = False  # pragma: no mutate
    export.add_argument("--output", type=Path, required=True, help="the schema file to write")
    return parser


def validate(project: Path) -> int:
    try:
        load(project)
    except ProjectError as error:
        sys.stderr.writelines(f"{project}: {problem}\n" for problem in error.problems)
        return 1
    sys.stdout.write(f"{project}: valid\n")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    arguments = parser.parse_args(argv)
    if arguments.command == "validate":
        return validate(arguments.project)
    if arguments.command == "schema":
        textfile.write(arguments.output, schema.render())
        return 0
    parser.print_help()
    return 0
