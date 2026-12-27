import tempfile
import unittest
from pathlib import Path

import yaml

from animonio.maintenance.inventory.check import KNOWN_HOSTS
from animonio.maintenance.inventory.scaffold import SCAFFOLD_HOST, scaffold
from animonio.maintenance.inventory.schema import MARKER, parse_schema

SCHEMA = parse_schema(
    {
        "variables": {
            "ansible_host": {
                "type": "str",
                "description": "Address.",
                "required_for": ["ssh"],
                "secret": False,
            },
            "ansible_connection": {
                "type": "str",
                "description": "Connection.",
                "required_for": ["local", "ssh"],
                "secret": False,
                "scaffold": "ssh",
            },
            "interpreter": {
                "type": "str",
                "description": "Local only.",
                "required_for": ["local"],
                "secret": False,
            },
            "token": {
                "type": "str",
                "description": "Token.",
                "required_for": ["ssh"],
                "secret": True,
            },
        }
    }
)


def read(path: Path) -> object:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


class ScaffoldTest(unittest.TestCase):
    def test_new_inventory_has_groups_marked_values_vault_and_key_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            inventory = Path(directory) / "production"
            scaffold(inventory, SCHEMA)
            host_vars = inventory / "host_vars" / SCAFFOLD_HOST
            self.assertEqual(
                read(inventory / "hosts.yml"),
                {
                    "animonio_servers": {
                        "hosts": {SCAFFOLD_HOST: None},
                        "children": {"gpu_servers": {"hosts": None}},
                    }
                },
            )
            self.assertEqual(
                read(host_vars / "main.yml"), {"ansible_connection": "ssh", "ansible_host": MARKER}
            )
            self.assertEqual(read(host_vars / "vault.yml"), {"token": MARKER})
            self.assertEqual((inventory / KNOWN_HOSTS).read_text(encoding="utf-8"), "")

    def test_variables_keep_schema_order(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            inventory = Path(directory) / "production"
            scaffold(inventory, SCHEMA)
            text = (inventory / "host_vars" / SCAFFOLD_HOST / "main.yml").read_text(
                encoding="utf-8"
            )
        self.assertLess(text.index("ansible_host"), text.index("ansible_connection"))

    def test_groups_list_hosts_before_children(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            inventory = Path(directory) / "production"
            scaffold(inventory, SCHEMA)
            text = (inventory / "hosts.yml").read_text(encoding="utf-8")
        self.assertLess(text.index("hosts:"), text.index("children:"))

    def test_schema_without_secrets_creates_no_vault_file(self) -> None:
        plain = {name: variable for name, variable in SCHEMA.items() if not variable.secret}
        with tempfile.TemporaryDirectory() as directory:
            inventory = Path(directory) / "production"
            scaffold(inventory, plain)
            self.assertFalse((inventory / "host_vars" / SCAFFOLD_HOST / "vault.yml").exists())

    def test_existing_inventory_is_never_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            inventory = Path(directory)
            with self.assertRaises(FileExistsError) as raised:
                scaffold(inventory, SCHEMA)
        self.assertEqual(str(raised.exception), f"{inventory} already exists")
