import unittest
from typing import Any

from pydantic import ValidationError

from animonio.spec.character import SHA256_PATTERN
from animonio.spec.problems import PATTERN_MESSAGES, Problem, from_validation_error
from animonio.spec.workflow import Declaration, Target


def declaration(**fields: Any) -> dict[str, Any]:
    document: dict[str, Any] = {
        "description": "Draws an image.",
        "models": {"model.safetensors": "a" * 64},
        "seed": [{"node": "7", "input": "noise_seed"}],
        "inputs": {
            "prompt": {
                "description": "What the image shows.",
                "type": "text",
                "targets": [{"node": "4", "input": "text"}],
            }
        },
        "outputs": {"image": {"description": "The image.", "node": "13"}},
    }
    document.update(fields)
    return document


def problems(document: dict[str, Any]) -> list[Problem]:
    with unittest.TestCase().assertRaises(ValidationError) as raised:
        Declaration.model_validate(document)
    return from_validation_error(raised.exception)


class DeclarationTest(unittest.TestCase):
    def test_a_declaration_names_its_seed_targets_inputs_and_outputs(self) -> None:
        parsed = Declaration.model_validate(declaration())
        self.assertEqual(parsed.seed, [Target(node="7", input="noise_seed")])
        self.assertEqual(parsed.inputs["prompt"].type, "text")
        self.assertEqual(parsed.outputs["image"].node, "13")

    def test_a_workflow_without_noise_has_no_seed_targets_and_may_take_no_input(self) -> None:
        parsed = Declaration.model_validate(declaration(seed=[], inputs={}))
        self.assertEqual((parsed.seed, parsed.inputs), ([], {}))

    def test_every_field_is_required_and_one_output_is_needed(self) -> None:
        self.assertEqual(
            problems({}),
            [
                Problem(field, "is required")
                for field in ("description", "models", "seed", "inputs", "outputs")
            ],
        )
        self.assertEqual(
            problems(declaration(outputs={})),
            [Problem("outputs", "Dictionary should have at least 1 item after validation, not 0")],
        )
        self.assertEqual(
            problems(declaration(models={})),
            [Problem("models", "Dictionary should have at least 1 item after validation, not 0")],
        )

    def test_every_model_file_is_pinned_by_its_sha256(self) -> None:
        self.assertEqual(
            problems(declaration(models={"model.safetensors": "abc"})),
            [Problem("models.model.safetensors", PATTERN_MESSAGES[SHA256_PATTERN])],
        )

    def test_node_ids_are_digits_joined_by_colons_and_must_be_strings(self) -> None:
        for node in ("6", "75:12", "1:2:3"):
            with self.subTest(node=node):
                Declaration.model_validate(declaration(seed=[{"node": node, "input": "seed"}]))
        not_a_node = "must be a node id of the graph, such as 6 or 75:12"
        self.assertEqual(
            problems(declaration(seed=[{"node": "seven", "input": "seed"}])),
            [Problem("seed[0].node", not_a_node)],
        )
        self.assertEqual(
            problems(declaration(seed=[{"node": "75:", "input": "seed"}])),
            [Problem("seed[0].node", not_a_node)],
        )
        self.assertEqual(
            problems(declaration(seed=[{"node": 7, "input": "seed"}])),
            [Problem("seed[0].node", "Input should be a valid string")],
        )

    def test_an_input_has_a_known_type_and_at_least_one_target(self) -> None:
        bad = {"description": "Size.", "type": "colour", "targets": []}
        self.assertEqual(
            problems(declaration(inputs={"size": bad})),
            [
                Problem(
                    "inputs.size.type",
                    "Input should be 'text', 'integer', 'number', 'image' or 'audio'",
                ),
                Problem(
                    "inputs.size.targets",
                    "List should have at least 1 item after validation, not 0",
                ),
            ],
        )

    def test_names_follow_the_id_rule_and_unknown_fields_are_rejected(self) -> None:
        output = {"description": "The image.", "node": "13", "format": "png"}
        self.assertEqual(
            problems(declaration(outputs={"Image": output})),
            [
                Problem(
                    "outputs.Image",
                    "key must be lowercase letters and digits joined by single hyphens, "
                    "such as intro-2",
                ),
                Problem("outputs.Image.format", "is not a known field"),
            ],
        )
