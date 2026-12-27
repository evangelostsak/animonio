from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

import yaml

from animonio import textfile
from animonio.maintenance.inventory.schema import MARKER, TYPES, Variable

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping
    from pathlib import Path

VAULT_HEADER = "$ANSIBLE_VAULT;"
KNOWN_HOSTS = "known-hosts"


class VaultValue:
    pass


class VaultLoader(yaml.SafeLoader):
    pass


def _vault_value(_loader: yaml.SafeLoader, _node: yaml.Node) -> VaultValue:
    return VaultValue()


VaultLoader.add_constructor("!vault", _vault_value)


def check_value(host: str, variable: Variable, value: object) -> list[str]:
    if value == MARKER:
        return [f"{host}: {variable.name} still needs a value"]
    expected = TYPES[variable.type]
    if not isinstance(value, expected) or (expected is int and isinstance(value, bool)):
        return [f"{host}: {variable.name} must be a {variable.type}"]
    if variable.choices is not None and value not in variable.choices:
        return [f"{host}: {variable.name} must be one of {', '.join(variable.choices)}"]
    if variable.pattern is not None and not re.search(variable.pattern, str(value)):
        return [f"{host}: {variable.name} must match {variable.pattern}"]
    return []


def check_hosts(
    hostvars: Mapping[str, Mapping[str, object]], schema: Mapping[str, Variable]
) -> list[str]:
    errors: list[str] = []
    for host, variables in sorted(hostvars.items()):
        for name, value in sorted(variables.items()):
            if name in schema:
                errors += check_value(host, schema[name], value)
            else:
                errors.append(f"{host}: {name} is not declared in the inventory schema")
        if "ansible_connection" not in variables:
            errors.append(f"{host}: ansible_connection is required")
            continue
        connection = variables["ansible_connection"]
        errors += [
            f"{host}: {variable.name} is required for {connection} hosts"
            for variable in schema.values()
            if connection in variable.required_for and variable.name not in variables
        ]
    return errors


def _entries(node: object) -> Iterator[tuple[str, object]]:
    if isinstance(node, dict):
        for key, value in node.items():
            yield str(key), value
            yield from _entries(value)


def check_secrets(inventory: Path, schema: Mapping[str, Variable]) -> list[str]:
    secrets = {name for name, variable in schema.items() if variable.secret}
    errors = []
    for path in sorted(inventory.rglob("*.yml")):
        text = textfile.read(path)
        if text.startswith(VAULT_HEADER):
            continue
        document = yaml.load(text, Loader=VaultLoader)  # noqa: S506
        errors += [
            f"{path.relative_to(inventory)}: {key} is a secret and must be vault-encrypted"
            for key, value in _entries(document)
            if key in secrets and not isinstance(value, VaultValue)
        ]
    return errors


def check_known_hosts(inventory: Path, hostvars: Mapping[str, Mapping[str, object]]) -> list[str]:
    uses_ssh = any(variables.get("ansible_connection") == "ssh" for variables in hostvars.values())
    known_hosts = inventory / KNOWN_HOSTS
    pinned = known_hosts.is_file() and textfile.read(known_hosts).strip()
    if uses_ssh and not pinned:
        return [
            f"{KNOWN_HOSTS}: pin every SSH host key with 'ssh-keyscan -H <host> >> {known_hosts}'"
        ]
    return []


def check(inventory: Path, schema: Mapping[str, Variable], listing: Mapping[str, Any]) -> list[str]:
    hostvars = listing["_meta"]["hostvars"]
    if not hostvars:
        return ["the inventory defines no hosts"]
    return (
        check_hosts(hostvars, schema)
        + check_secrets(inventory, schema)
        + check_known_hosts(inventory, hostvars)
    )
