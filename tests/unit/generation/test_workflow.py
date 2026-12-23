import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

import yaml

from animonio.character.errors import FileProblem, file_problem
from animonio.generation.workflow import Value, WorkflowError, bind, load_workflow, values
from animonio.spec.problems import Problem, SpecError
from tests.unit.spec.test_workflow import declaration

GRAPH: dict[str, Any] = {
    "4": {"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["2", 0]}},
    "7": {"class_type": "RandomNoise", "inputs": {"noise_seed": 0}},
    "9": {"class_type": "Flux2Scheduler", "inputs": {"steps": 4, "width": 1024}},
    "10": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": 1024, "batch_size": 1}},
    "12": {"class_type": "LoadImage", "inputs": {"image": "reference.png"}},
    "13": {"class_type": "SaveImage", "inputs": {"images": ["11", 0], "filename_prefix": "x"}},
    "14": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0]}},
    "16": {"class_type": "LoadAudio", "inputs": {"audio": "speech.wav"}},
}
INPUTS: dict[str, Any] = {
    "prompt": {
        "description": "Prompt.",
        "type": "text",
        "targets": [{"node": "4", "input": "text"}],
    },
    "width": {
        "description": "Width.",
        "type": "integer",
        "targets": [{"node": "9", "input": "width"}, {"node": "10", "input": "width"}],
    },
    "strength": {
        "description": "Strength.",
        "type": "number",
        "targets": [{"node": "9", "input": "steps"}],
    },
    "reference": {
        "description": "Reference.",
        "type": "image",
        "targets": [{"node": "12", "input": "image"}],
    },
    "speech": {
        "description": "Speech.",
        "type": "audio",
        "targets": [{"node": "16", "input": "audio"}],
    },
}


class WorkflowTest(unittest.TestCase):
    directory: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        self.reference = self.directory / "reference.png"
        self.reference.write_bytes(b"\x89PNG")
        self.speech = self.directory / "speech.wav"
        self.speech.write_bytes(b"RIFF")

    def write(self, document: dict[str, Any], graph: object = GRAPH) -> Path:
        path = self.directory / "draw.yml"
        path.write_text(yaml.safe_dump(document), encoding="utf-8")
        path.with_suffix(".json").write_text(json.dumps(graph), encoding="utf-8")
        return path

    def problems(self, document: dict[str, Any], graph: object = GRAPH) -> list[FileProblem]:
        path = self.write(document, graph)
        with self.assertRaises(WorkflowError) as raised:
            load_workflow(path)
        return raised.exception.problems


class LoadTest(WorkflowTest):
    def test_a_workflow_is_its_declaration_next_to_its_api_format_graph(self) -> None:
        path = self.write(declaration(inputs=INPUTS))
        workflow = load_workflow(path)
        self.assertEqual(workflow.path, path)
        self.assertEqual(workflow.graph, GRAPH)
        self.assertEqual(sorted(workflow.declaration.inputs), sorted(INPUTS))

    def test_a_broken_declaration_names_its_path(self) -> None:
        path = self.directory / "draw.yml"
        path.write_text("seed: [", encoding="utf-8")
        with self.assertRaises(WorkflowError) as raised:
            load_workflow(path)
        self.assertEqual([problem.path for problem in raised.exception.problems], [path])
        self.assertEqual(
            self.problems({"description": "Draws."}),
            [
                FileProblem(path, Problem(field, "is required"))
                for field in ("models", "seed", "inputs", "outputs")
            ],
        )
        with self.assertRaises(WorkflowError) as raised:
            load_workflow(path)
        self.assertEqual(
            str(raised.exception),
            f"{path}: models: is required\n{path}: seed: is required\n"
            f"{path}: inputs: is required\n{path}: outputs: is required",
        )

    def test_a_missing_or_broken_graph_names_its_path(self) -> None:
        path = self.write(declaration())
        graph = path.with_suffix(".json")
        graph.unlink()
        with self.assertRaises(WorkflowError) as raised:
            load_workflow(path)
        self.assertEqual(
            raised.exception.problems,
            [file_problem(graph, "cannot be read: No such file or directory")],
        )
        for text, message in (
            ('{"4": ', "is not JSON: Expecting value at line 1, column 7"),
            ("caf\xe9".encode("latin-1"), "is not UTF-8 text"),
        ):
            with self.subTest(text=text):
                if isinstance(text, bytes):
                    graph.write_bytes(text)
                else:
                    graph.write_text(text, encoding="utf-8")
                with self.assertRaises(WorkflowError) as raised:
                    load_workflow(path)
                self.assertEqual(raised.exception.problems, [file_problem(graph, message)])

    def test_every_node_of_the_graph_has_a_class_and_inputs(self) -> None:
        graph = self.directory / "draw.json"
        self.assertEqual(
            self.problems(declaration(), {"4": {"inputs": {}}, "7": {"class_type": "X"}}),
            [
                FileProblem(graph, Problem("4.class_type", "is required")),
                FileProblem(graph, Problem("7.inputs", "is required")),
            ],
        )
        self.assertEqual(
            self.problems(declaration(), []),
            [FileProblem(graph, Problem("", "must be a mapping"))],
        )

    def test_targets_name_value_inputs_of_nodes_in_the_graph_once(self) -> None:
        path = self.directory / "draw.yml"
        inputs = {
            "prompt": {
                "description": "Prompt.",
                "type": "text",
                "targets": [
                    {"node": "5", "input": "text"},
                    {"node": "4", "input": "clip"},
                    {"node": "4", "input": "style"},
                    {"node": "7", "input": "noise_seed"},
                ],
            }
        }
        self.assertEqual(
            self.problems(declaration(inputs=inputs)),
            [
                FileProblem(path, Problem(where, message))
                for where, message in (
                    ("inputs.prompt.targets[0]", "node 5 is not in the graph"),
                    (
                        "inputs.prompt.targets[1]",
                        (
                            "input clip of node 4 (CLIPTextEncode) is a link to another node, "
                            "not a value"
                        ),
                    ),
                    (
                        "inputs.prompt.targets[2]",
                        "input style of node 4 (CLIPTextEncode) is not in the graph",
                    ),
                    (
                        "inputs.prompt.targets[3]",
                        "input noise_seed of node 7 (RandomNoise) already receives another value",
                    ),
                )
            ],
        )

    def test_seed_targets_are_checked_like_input_targets(self) -> None:
        path = self.directory / "draw.yml"
        seed = [{"node": "7", "input": "noise_seed"}, {"node": "8", "input": "noise_seed"}]
        self.assertEqual(
            self.problems(declaration(seed=seed)),
            [FileProblem(path, Problem("seed[1]", "node 8 is not in the graph"))],
        )

    def test_outputs_name_save_image_nodes_of_the_graph(self) -> None:
        path = self.directory / "draw.yml"
        outputs = {
            "image": {"description": "Image.", "node": "14"},
            "mask": {"description": "Mask.", "node": "15"},
        }
        self.assertEqual(
            self.problems(declaration(outputs=outputs)),
            [
                FileProblem(
                    path,
                    Problem(
                        "outputs.image.node", "node 14 is a VAEDecode node, not a SaveImage node"
                    ),
                ),
                FileProblem(path, Problem("outputs.mask.node", "node 15 is not in the graph")),
            ],
        )


class ValuesTest(WorkflowTest):
    def given(self, **overrides: str) -> list[tuple[str, str]]:
        pairs = {"prompt": "a fox", "width": "-512", "strength": "0.5"}
        pairs |= {"reference": str(self.reference), "speech": str(self.speech)}
        pairs.update(overrides)
        return list(pairs.items())

    def failures(self, pairs: list[tuple[str, str]]) -> list[Problem]:
        workflow = load_workflow(self.write(declaration(inputs=INPUTS)))
        with self.assertRaises(SpecError) as raised:
            values(workflow, pairs)
        return raised.exception.problems

    def test_values_are_parsed_by_the_type_of_their_input(self) -> None:
        workflow = load_workflow(self.write(declaration(inputs=INPUTS)))
        self.assertEqual(
            values(workflow, self.given(strength="1e-1")),
            {
                "prompt": "a fox",
                "width": -512,
                "strength": 0.1,
                "reference": self.reference,
                "speech": self.speech,
            },
        )

    def test_every_input_is_required_once_and_unknown_inputs_are_refused(self) -> None:
        pairs = [*self.given(), ("prompt", "a cat"), ("style", "flat"), ("style", "anime")]
        pairs = [pair for pair in pairs if pair[0] != "width"]
        self.assertEqual(
            self.failures(pairs),
            [
                Problem("input prompt", "is given more than once"),
                Problem("input style", "is given more than once"),
                Problem("input style", "is not an input of the workflow"),
                Problem("input width", "is required"),
            ],
        )
        pairs = [pair for pair in self.given(width="wide") if pair[0] != "prompt"]
        self.assertEqual(
            self.failures(pairs),
            [
                Problem("input prompt", "is required"),
                Problem("input width", "'wide' is not a whole number"),
            ],
        )

    def test_values_that_do_not_fit_their_type_are_refused(self) -> None:
        missing = str(self.directory / "missing.png")
        silent = str(self.directory / "missing.wav")
        given = self.given(width="1.5", strength="inf", reference=missing, speech=silent)
        self.assertEqual(
            self.failures(given),
            [
                Problem("input reference", f"{missing!r} is not a file"),
                Problem("input speech", f"{silent!r} is not a file"),
                Problem("input strength", "'inf' is not a finite number"),
                Problem("input width", "'1.5' is not a whole number"),
            ],
        )
        folder = str(self.directory)
        given = self.given(width="", strength="half", reference=folder, speech=folder)
        self.assertEqual(
            self.failures(given),
            [
                Problem("input reference", f"{folder!r} is not a file"),
                Problem("input speech", f"{folder!r} is not a file"),
                Problem("input strength", "'half' is not a finite number"),
                Problem("input width", "'' is not a whole number"),
            ],
        )


class BindTest(WorkflowTest):
    def test_the_seed_and_every_value_replace_their_targets_in_a_copy(self) -> None:
        workflow = load_workflow(self.write(declaration(inputs=INPUTS)))
        bound: dict[str, Value] = {
            "prompt": "a fox",
            "width": 512,
            "strength": 0.5,
            "reference": "ab.png",
            "speech": "cd.wav",
        }
        graph = bind(workflow, bound, 42)
        self.assertEqual(graph["7"]["inputs"], {"noise_seed": 42})
        self.assertEqual(graph["4"]["inputs"], {"text": "a fox", "clip": ["2", 0]})
        self.assertEqual(graph["9"]["inputs"], {"steps": 0.5, "width": 512})
        self.assertEqual(graph["10"]["inputs"], {"width": 512, "batch_size": 1})
        self.assertEqual(graph["12"]["inputs"], {"image": "ab.png"})
        self.assertEqual(graph["16"]["inputs"], {"audio": "cd.wav"})
        self.assertEqual(workflow.graph, GRAPH)
