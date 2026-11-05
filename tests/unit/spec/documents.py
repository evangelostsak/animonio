from typing import Any

from pydantic import ValidationError

from animonio.spec.models import Project

VOICE = {"engine": "speech", "model": "kokoro", "voice": "af_heart"}
LINE = {"id": "l01", "voice": "narrator", "text": "Hi."}


def minimal() -> dict[str, Any]:
    return {
        "format": {"width": 1920, "height": 1080, "fps": 30},
        "voices": {"narrator": dict(VOICE)},
        "scenes": [{"id": "intro", "lines": [dict(LINE)]}],
    }


def with_scene(**fields: object) -> dict[str, Any]:
    document = minimal()
    document["scenes"][0].update(fields)
    return document


def with_line(**fields: object) -> dict[str, Any]:
    document = minimal()
    document["scenes"][0]["lines"][0].update(fields)
    return document


def errors(document: object) -> list[tuple[tuple[str | int, ...], str]]:
    try:
        Project.model_validate(document)
    except ValidationError as error:
        return [(tuple(details["loc"]), details["type"]) for details in error.errors()]
    return []
