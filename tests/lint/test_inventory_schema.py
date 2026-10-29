import unittest

import yaml

from animonio.inventory.schema import load_schema
from tests.repository import ROOT

SCHEMA_PATH = ROOT / "inventories" / "schema.yml"
REFERENCE = (ROOT / "docs" / "deployment" / "inventory.md").read_text(encoding="utf-8")


class InventorySchemaTest(unittest.TestCase):
    def test_schema_parses(self) -> None:
        self.assertTrue(load_schema(SCHEMA_PATH))

    def test_every_variable_has_an_example(self) -> None:
        variables = yaml.safe_load(SCHEMA_PATH.read_text(encoding="utf-8"))["variables"]
        missing = sorted(name for name, spec in variables.items() if "example" not in spec)
        self.assertEqual(missing, [])

    def test_roles_define_no_defaults_for_inventory_variables(self) -> None:
        schema = load_schema(SCHEMA_PATH)
        offenders = sorted(
            f"{path.relative_to(ROOT).as_posix()}: {name}"
            for path in (ROOT / "roles").glob("*/defaults/*.yml")
            for name in yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            if name in schema
        )
        self.assertEqual(offenders, [])

    def test_reference_documents_every_variable(self) -> None:
        missing = sorted(
            name for name in load_schema(SCHEMA_PATH) if f"| `{name}` |" not in REFERENCE
        )
        self.assertEqual(missing, [])
