from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from animonio.maintenance.images.pins import find
from animonio.maintenance.images.propose import groups, propose
from animonio.maintenance.images.pulls import Checkout, PullError
from animonio.maintenance.images.registry import RegistryError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from animonio.maintenance.images.propose import Proposal


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m animonio.maintenance.images")
    parser.allow_abbrev = False  # pragma: no mutate
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--pull-requests", action="store_true")
    return parser


def described(proposal: Proposal) -> str:
    """Returns the pinned and the proposed version and the rule of the pin in one line."""
    old, new = proposal.old, proposal.new
    if not proposal.changes:
        found = "nothing newer"
    elif new.tag == old.tag:
        found = f"newer build {new.digest[:19]}"
    else:
        found = f"{new.tag}{' (new major version)' if proposal.major else ''}"
    rule = f"; {proposal.rule.says}: {proposal.rule.reason}" if proposal.rule is not None else ""
    return f"{old.name}:{old.tag}: {found}{rule}\n"


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    checkout = Checkout(Path.cwd())
    code = 0
    try:
        if arguments.pull_requests:
            checkout.require_clean()
        found = groups(find(checkout.root))
    except PullError as error:
        sys.stderr.write(f"{error}\n")
        return 1
    for pins in found:
        try:
            proposal = propose(pins, datetime.now(UTC))
            sys.stdout.write(described(proposal))
            if arguments.dry_run or not proposal.changes:
                continue
            if arguments.pull_requests:
                sys.stdout.write(f"  {checkout.open(proposal)}\n")
            else:
                proposal.write()
        except (RegistryError, PullError) as error:
            code = 1
            sys.stderr.write(f"{pins[0].image.name}:{pins[0].image.tag}: {error}\n")
    return code
