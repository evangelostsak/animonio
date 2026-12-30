import unittest

import yaml

from animonio.maintenance.inventory.check import check_hosts
from animonio.maintenance.inventory.scaffold import GROUPS, SCAFFOLD_HOST
from animonio.maintenance.inventory.schema import load_schema
from tests.repository import ROOT

SCHEMA_PATH = ROOT / "inventories" / "schema.yml"
EXAMPLE = ROOT / "examples" / "inventory"
REFERENCE = (ROOT / "docs" / "deployment" / "inventory.md").read_text(encoding="utf-8")


class InventorySchemaTest(unittest.TestCase):
    def test_schema_parses(self) -> None:
        self.assertTrue(load_schema(SCHEMA_PATH))

    def test_every_variable_has_an_example(self) -> None:
        variables = yaml.safe_load(SCHEMA_PATH.read_text(encoding="utf-8"))["variables"]
        missing = sorted(name for name, spec in variables.items() if "example" not in spec)
        self.assertEqual(missing, [])

    def test_the_example_inventory_sets_every_variable_of_a_server_to_its_example(self) -> None:
        schema = load_schema(SCHEMA_PATH)
        variables = yaml.safe_load(SCHEMA_PATH.read_text(encoding="utf-8"))["variables"]
        hosts = yaml.safe_load((EXAMPLE / "hosts.yml").read_text(encoding="utf-8"))
        main = EXAMPLE / "host_vars" / SCAFFOLD_HOST / "main.yml"
        values = yaml.safe_load(main.read_text(encoding="utf-8"))
        self.assertEqual(hosts, GROUPS)
        self.assertEqual(
            values,
            {
                name: spec["example"]
                for name, spec in variables.items()
                if "ssh" in spec["required_for"]
            },
        )
        self.assertEqual(check_hosts({SCAFFOLD_HOST: values}, schema), [])

    def test_roles_define_no_defaults_for_inventory_variables(self) -> None:
        schema = load_schema(SCHEMA_PATH)
        offenders = sorted(
            f"{path.relative_to(ROOT).as_posix()}: {name}"
            for path in (ROOT / "roles").glob("*/defaults/*.yml")
            for name in yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            if name in schema
        )
        self.assertEqual(offenders, [])

    def test_every_role_argument_is_declared_in_the_schema(self) -> None:
        schema = load_schema(SCHEMA_PATH)
        undeclared = sorted(
            f"{path.relative_to(ROOT).as_posix()}: {name}"
            for path in (ROOT / "roles").glob("*/meta/argument_specs.yml")
            for spec in yaml.safe_load(path.read_text(encoding="utf-8"))["argument_specs"].values()
            for name in spec["options"]
            if name not in schema
        )
        self.assertEqual(undeclared, [])

    def test_every_role_argument_is_required_without_a_default(self) -> None:
        loose = sorted(
            f"{path.relative_to(ROOT).as_posix()}: {name}"
            for path in (ROOT / "roles").glob("*/meta/argument_specs.yml")
            for spec in yaml.safe_load(path.read_text(encoding="utf-8"))["argument_specs"].values()
            for name, option in spec["options"].items()
            if option.get("required") is not True or "default" in option
        )
        self.assertEqual(loose, [])

    def test_reference_documents_every_variable(self) -> None:
        missing = sorted(
            name for name in load_schema(SCHEMA_PATH) if f"| `{name}` |" not in REFERENCE
        )
        self.assertEqual(missing, [])
