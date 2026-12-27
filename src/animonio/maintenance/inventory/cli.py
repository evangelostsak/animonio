from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from animonio.maintenance.inventory.check import check
from animonio.maintenance.inventory.scaffold import scaffold
from animonio.maintenance.inventory.schema import MARKER, load_schema

if TYPE_CHECKING:
    from collections.abc import Sequence


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m animonio.maintenance.inventory", allow_abbrev=False
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("check", "new"):
        command = commands.add_parser(name, allow_abbrev=False)  # pragma: no mutate
        command.add_argument("--schema", required=True, type=Path)
        command.add_argument("--inventory", required=True, type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    schema = load_schema(arguments.schema)
    if arguments.command == "new":
        scaffold(arguments.inventory, schema)
        sys.stdout.write(f"{arguments.inventory}: replace every {MARKER}, then encrypt vault.yml\n")
        return 0
    errors = check(arguments.inventory, schema, json.load(sys.stdin))
    sys.stderr.writelines(f"{arguments.inventory}: {error}\n" for error in errors)
    return 1 if errors else 0
