from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import yaml

from animonio import textfile

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

MARKER = "FILL_ME"
TYPES: dict[str, type] = {"str": str, "bool": bool, "int": int, "list": list, "dict": dict}
REQUIRED_KEYS = frozenset({"type", "description", "required_for", "secret"})
OPTIONAL_KEYS = frozenset({"choices", "pattern", "scaffold", "example"})


class SchemaError(ValueError):
    pass


@dataclass(frozen=True)
class Variable:
    name: str
    type: str
    description: str
    required_for: frozenset[str]
    secret: bool
    choices: tuple[str, ...] | None
    pattern: str | None
    scaffold: object


def parse_variable(name: str, spec: Mapping[str, Any]) -> Variable:
    missing = REQUIRED_KEYS - spec.keys()
    unknown = spec.keys() - REQUIRED_KEYS - OPTIONAL_KEYS
    if missing or unknown:
        message = f"{name}: missing keys {sorted(missing)}, unknown keys {sorted(unknown)}"
        raise SchemaError(message)
    if spec["type"] not in TYPES:
        message = f"{name}: unknown type {spec['type']!r}"
        raise SchemaError(message)
    choices = spec.get("choices")
    # Exception: no scaffold value means the operator must supply one, which MARKER flags.
    scaffold = spec.get("scaffold", MARKER)
    return Variable(
        name=name,
        type=spec["type"],
        description=spec["description"],
        required_for=frozenset(spec["required_for"]),
        secret=spec["secret"],
        choices=None if choices is None else tuple(choices),
        pattern=spec.get("pattern"),
        scaffold=scaffold,
    )


def parse_schema(document: Mapping[str, Any]) -> dict[str, Variable]:
    return {name: parse_variable(name, spec) for name, spec in document["variables"].items()}


def load_schema(path: Path) -> dict[str, Variable]:
    return parse_schema(yaml.safe_load(textfile.read(path)))
