from __future__ import annotations

import copy
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, TypeAdapter, ValidationError

from animonio import textfile
from animonio.character.errors import FileProblem, file_problem, located
from animonio.spec.load import parse
from animonio.spec.problems import Problem, SpecError, from_validation_error
from animonio.spec.workflow import Declaration, Target

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

GRAPH_SUFFIX = ".json"
SAVE_IMAGE = "SaveImage"
INTEGER = re.compile(r"^-?[0-9]+$")
UPLOADED = frozenset({"image", "audio"})

type Value = str | int | float


class Node(BaseModel):
    class_type: str
    inputs: dict[str, Any]


GRAPH = TypeAdapter(dict[str, Node])


class WorkflowError(Exception):
    def __init__(self, problems: list[FileProblem]) -> None:
        super().__init__("\n".join(str(problem) for problem in problems))
        self.problems = problems


@dataclass(frozen=True)
class Workflow:
    path: Path
    declaration: Declaration
    graph: dict[str, Any]


def read_declaration(path: Path) -> Declaration:
    try:
        return Declaration.model_validate(parse(path))
    except SpecError as error:
        raise WorkflowError(located(path, error.problems)) from None
    except ValidationError as error:
        raise WorkflowError(located(path, from_validation_error(error))) from None


def read_graph(path: Path) -> dict[str, Any]:
    try:
        text = textfile.read(path)
    except OSError as error:
        raise WorkflowError([file_problem(path, f"cannot be read: {error.strerror}")]) from None
    except UnicodeDecodeError:
        raise WorkflowError([file_problem(path, "is not UTF-8 text")]) from None
    try:
        graph = json.loads(text)
    except json.JSONDecodeError as error:
        where = f"line {error.lineno}, column {error.colno}"
        raise WorkflowError([file_problem(path, f"is not JSON: {error.msg} at {where}")]) from None
    try:
        GRAPH.validate_python(graph)
    except ValidationError as error:
        raise WorkflowError(located(path, from_validation_error(error))) from None
    return dict(graph)


def targets(declaration: Declaration) -> Iterator[tuple[str, Target]]:
    for index, target in enumerate(declaration.seed):
        yield f"seed[{index}]", target
    for name, entry in declaration.inputs.items():
        for index, target in enumerate(entry.targets):
            yield f"inputs.{name}.targets[{index}]", target


def target_problems(declaration: Declaration, graph: Mapping[str, Any]) -> Iterator[Problem]:
    seen: set[tuple[str, str]] = set()
    for where, target in targets(declaration):
        node = graph.get(target.node)
        if node is None:
            yield Problem(where, f"node {target.node} is not in the graph")
            continue
        named = f"input {target.input} of node {target.node} ({node['class_type']})"
        if target.input not in node["inputs"]:
            yield Problem(where, f"{named} is not in the graph")
        elif isinstance(node["inputs"][target.input], list):
            yield Problem(where, f"{named} is a link to another node, not a value")
        elif (target.node, target.input) in seen:
            yield Problem(where, f"{named} already receives another value")
        seen.add((target.node, target.input))


def output_problems(declaration: Declaration, graph: Mapping[str, Any]) -> Iterator[Problem]:
    for name, output in declaration.outputs.items():
        where = f"outputs.{name}.node"
        node = graph.get(output.node)
        if node is None:
            yield Problem(where, f"node {output.node} is not in the graph")
        elif node["class_type"] != SAVE_IMAGE:
            found = node["class_type"]
            yield Problem(where, f"node {output.node} is a {found} node, not a {SAVE_IMAGE} node")


def load_workflow(path: Path) -> Workflow:
    declaration = read_declaration(path)
    graph = read_graph(path.with_suffix(GRAPH_SUFFIX))
    problems = [
        *target_problems(declaration, graph),
        *output_problems(declaration, graph),
    ]
    if problems:
        raise WorkflowError(located(path, problems))
    return Workflow(path, declaration, graph)


def value_problem(kind: str, given: str) -> str | None:
    if kind == "integer" and not INTEGER.match(given):
        return f"{given!r} is not a whole number"
    if kind == "number":
        try:
            number = float(given)
        except ValueError:
            number = math.nan
        if not math.isfinite(number):
            return f"{given!r} is not a finite number"
    if kind in UPLOADED and not Path(given).is_file():
        return f"{given!r} is not a file"
    return None


def values(workflow: Workflow, pairs: Sequence[tuple[str, str]]) -> dict[str, Value | Path]:
    declared = workflow.declaration.inputs
    names = [name for name, _ in pairs]
    given = dict(pairs)
    problems = [
        Problem(f"input {name}", "is given more than once")
        for name in sorted({name for name in names if names.count(name) > 1})
    ]
    problems += [
        Problem(f"input {name}", "is not an input of the workflow")
        for name in given
        if name not in declared
    ]
    parsed: dict[str, Value | Path] = {}
    for name, entry in declared.items():
        if name not in given:
            problems.append(Problem(f"input {name}", "is required"))
            continue
        problem = value_problem(entry.type, given[name])
        if problem is not None:
            problems.append(Problem(f"input {name}", problem))
        elif entry.type == "integer":
            parsed[name] = int(given[name])
        elif entry.type == "number":
            parsed[name] = float(given[name])
        elif entry.type in UPLOADED:
            parsed[name] = Path(given[name])
        else:
            parsed[name] = given[name]
    if problems:
        raise SpecError(problems)
    return parsed


def bind(workflow: Workflow, bound: Mapping[str, Value], seed: int) -> dict[str, Any]:
    graph = copy.deepcopy(workflow.graph)
    for target in workflow.declaration.seed:
        graph[target.node]["inputs"][target.input] = seed
    for name, entry in workflow.declaration.inputs.items():
        for target in entry.targets:
            graph[target.node]["inputs"][target.input] = bound[name]
    return graph
