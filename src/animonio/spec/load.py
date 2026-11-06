from __future__ import annotations

from collections.abc import Hashable
from typing import TYPE_CHECKING, Any, override

import yaml
from pydantic import ValidationError

from animonio import textfile
from animonio.spec import checks
from animonio.spec.engines import Engines
from animonio.spec.models import Project
from animonio.spec.problems import Problem, SpecError, from_validation_error

if TYPE_CHECKING:
    from pathlib import Path

MERGE_TAG = "tag:yaml.org,2002:merge"


class UniqueKeyLoader(yaml.SafeLoader):
    @override
    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Hashable, Any]:
        seen: set[Hashable] = set()
        for key_node, _ in node.value:
            if key_node.tag == MERGE_TAG:
                continue
            key = self.construct_object(key_node, deep=deep)
            if isinstance(key, Hashable) and key in seen:
                problem = f"found duplicate key {key!r}"
                raise yaml.constructor.ConstructorError(None, None, problem, key_node.start_mark)
            if isinstance(key, Hashable):
                seen.add(key)
        return super().construct_mapping(node, deep=deep)


def yaml_problem(error: yaml.YAMLError) -> Problem:
    mark = getattr(error, "problem_mark", None)
    where = "" if mark is None else f"line {mark.line + 1}, column {mark.column + 1}"
    return Problem(where, getattr(error, "problem", None) or str(error))


def parse(path: Path) -> object:
    try:
        text = textfile.read(path)
    except OSError as error:
        raise SpecError([Problem("", f"cannot be read: {error.strerror}")]) from None
    except UnicodeDecodeError:
        raise SpecError([Problem("", "is not UTF-8 text")]) from None
    try:
        return yaml.load(text, Loader=UniqueKeyLoader)  # noqa: S506
    except yaml.YAMLError as error:
        raise SpecError([yaml_problem(error)]) from None


def load_engines(path: Path) -> Engines:
    try:
        return Engines.model_validate(parse(path))
    except ValidationError as error:
        raise SpecError(from_validation_error(error)) from None


def load(path: Path) -> Project:
    try:
        project = Project.model_validate(parse(path))
    except ValidationError as error:
        raise SpecError(from_validation_error(error)) from None
    problems = checks.check(project, path.parent)
    if problems:
        raise SpecError(problems)
    return project
