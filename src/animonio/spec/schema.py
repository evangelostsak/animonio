from __future__ import annotations

import json
from typing import Any

from animonio.spec.models import Project

DIALECT = "https://json-schema.org/draft/2020-12/schema"


def project_schema() -> dict[str, Any]:
    return {"$schema": DIALECT, **Project.model_json_schema()}


def render() -> str:
    return json.dumps(project_schema(), indent=2) + "\n"
