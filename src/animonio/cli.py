from __future__ import annotations

import argparse
from typing import TYPE_CHECKING

from animonio import __version__

if TYPE_CHECKING:
    from collections.abc import Sequence

DESCRIPTION = "Render animated videos with text-to-speech narration from a project file."


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="animonio", description=DESCRIPTION, allow_abbrev=False)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    parser.parse_args(argv)
    parser.print_help()
    return 0
