import json
import unittest

from animonio import textfile
from animonio.spec.models import Project
from animonio.spec.schema import DIALECT, project_schema, render
from tests.repository import ROOT

COMMITTED = ROOT / "schema" / "project.schema.json"


class SchemaTest(unittest.TestCase):
    def test_the_committed_schema_matches_the_models(self) -> None:
        self.assertEqual(
            textfile.read(COMMITTED), render(), "run 'make schema' and commit the result"
        )

    def test_the_schema_names_json_schema_2020_12_as_its_dialect(self) -> None:
        self.assertEqual(DIALECT, "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(project_schema()["$schema"], DIALECT)

    def test_the_schema_describes_the_project_model(self) -> None:
        schema = project_schema()
        self.assertEqual(schema["title"], "Animonio project")
        self.assertEqual(
            {key: value for key, value in schema.items() if key != "$schema"},
            Project.model_json_schema(),
        )

    def test_render_writes_indented_json_with_a_final_newline(self) -> None:
        text = render()
        self.assertEqual(json.loads(text), project_schema())
        self.assertEqual(text, json.dumps(project_schema(), indent=2) + "\n")
