import re
import unittest

from tests.repository import ROOT

COMPOSE = ROOT / "compose.yml"
ENV_EXAMPLE = ROOT / ".env.example"
SUBSTITUTION = re.compile(r"\$(?:\$|\{(?P<braced>[^}]*)\}|(?P<bare>[A-Za-z_][A-Za-z0-9_]*))")
REQUIRED = re.compile(r"^(?P<name>[A-Za-z_][A-Za-z0-9_]*):\?\S.*$")
ASSIGNMENT = re.compile(r"^(?P<name>[A-Za-z_][A-Za-z0-9_]*)=", re.MULTILINE)


def substitutions() -> list[re.Match[str]]:
    return [
        match
        for match in SUBSTITUTION.finditer(COMPOSE.read_text(encoding="utf-8"))
        if match["braced"] is not None or match["bare"] is not None
    ]


class ComposeVariableTest(unittest.TestCase):
    def test_every_variable_is_required_with_a_message(self) -> None:
        loose = [
            match.group(0)
            for match in substitutions()
            if match["braced"] is None or not REQUIRED.match(match["braced"])
        ]
        self.assertEqual(loose, [])

    def test_env_example_documents_exactly_the_variables_compose_reads(self) -> None:
        read = {
            required["name"]
            for match in substitutions()
            if match["braced"] is not None and (required := REQUIRED.match(match["braced"]))
        }
        documented = set(ASSIGNMENT.findall(ENV_EXAMPLE.read_text(encoding="utf-8")))
        self.assertEqual(sorted(documented), sorted(read))
