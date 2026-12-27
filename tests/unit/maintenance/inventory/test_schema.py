import tempfile
import unittest
from pathlib import Path

from animonio.maintenance.inventory.schema import (
    MARKER,
    SchemaError,
    Variable,
    load_schema,
    parse_schema,
    parse_variable,
)

MINIMAL = {"type": "str", "description": "A value.", "required_for": ["ssh"], "secret": False}


class ParseVariableTest(unittest.TestCase):
    def test_minimal_spec_marks_the_scaffold_for_the_owner(self) -> None:
        self.assertEqual(
            parse_variable("name", MINIMAL),
            Variable(
                name="name",
                type="str",
                description="A value.",
                required_for=frozenset({"ssh"}),
                secret=False,
                choices=None,
                pattern=None,
                scaffold=MARKER,
            ),
        )

    def test_optional_keys_are_kept(self) -> None:
        variable = parse_variable(
            "name",
            {**MINIMAL, "choices": ["a", "b"], "pattern": "^a", "scaffold": "a", "example": "a"},
        )
        self.assertEqual(variable.choices, ("a", "b"))
        self.assertEqual(variable.pattern, "^a")
        self.assertEqual(variable.scaffold, "a")

    def test_falsy_scaffold_is_kept_instead_of_the_marker(self) -> None:
        scaffold = parse_variable("name", {**MINIMAL, "scaffold": False}).scaffold
        self.assertIsInstance(scaffold, bool)
        self.assertFalse(scaffold)

    def test_missing_keys_are_rejected_by_name(self) -> None:
        with self.assertRaises(SchemaError) as raised:
            parse_variable("name", {"type": "str"})
        self.assertEqual(
            str(raised.exception),
            "name: missing keys ['description', 'required_for', 'secret'], unknown keys []",
        )

    def test_unknown_keys_are_rejected_by_name(self) -> None:
        with self.assertRaises(SchemaError) as raised:
            parse_variable("name", {**MINIMAL, "default": "x"})
        self.assertEqual(str(raised.exception), "name: missing keys [], unknown keys ['default']")

    def test_unknown_type_is_rejected(self) -> None:
        with self.assertRaises(SchemaError) as raised:
            parse_variable("name", {**MINIMAL, "type": "float"})
        self.assertEqual(str(raised.exception), "name: unknown type 'float'")


class ParseSchemaTest(unittest.TestCase):
    def test_every_variable_is_parsed_under_its_name(self) -> None:
        schema = parse_schema({"variables": {"a": MINIMAL, "b": {**MINIMAL, "secret": True}}})
        self.assertEqual(sorted(schema), ["a", "b"])
        self.assertTrue(schema["b"].secret)

    def test_load_schema_reads_yaml_from_disk(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "schema.yml"
            path.write_text(
                "variables:\n  a:\n    type: bool\n    description: Flag.\n"
                "    required_for: [local]\n    secret: false\n",
                encoding="utf-8",
            )
            schema = load_schema(path)
        self.assertEqual(schema["a"].type, "bool")
        self.assertEqual(schema["a"].required_for, frozenset({"local"}))
