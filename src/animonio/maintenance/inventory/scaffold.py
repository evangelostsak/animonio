from __future__ import annotations

from typing import TYPE_CHECKING

import yaml

from animonio import textfile
from animonio.maintenance.inventory.check import KNOWN_HOSTS

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from animonio.maintenance.inventory.schema import Variable

SCAFFOLD_HOST = "server"
GROUPS = {
    "animonio_servers": {
        "hosts": {SCAFFOLD_HOST: None},
        "children": {"gpu_servers": {"hosts": None}},
    }
}


def _dump(path: Path, document: object) -> None:
    textfile.write(path, yaml.safe_dump(document, sort_keys=False))  # pragma: no mutate


def scaffold(inventory: Path, schema: Mapping[str, Variable]) -> None:
    if inventory.exists():
        message = f"{inventory} already exists"
        raise FileExistsError(message)
    host_vars = inventory / "host_vars" / SCAFFOLD_HOST
    host_vars.mkdir(parents=True)
    _dump(inventory / "hosts.yml", GROUPS)
    required = [variable for variable in schema.values() if "ssh" in variable.required_for]
    _dump(host_vars / "main.yml", {v.name: v.scaffold for v in required if not v.secret})
    secrets = {v.name: v.scaffold for v in required if v.secret}
    if secrets:
        _dump(host_vars / "vault.yml", secrets)
    textfile.write(inventory / KNOWN_HOSTS, "")
