from pathlib import Path
from typing import Any

import yaml

WIDTH = 64
HEIGHT = 96
PART = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">'
    '<rect width="8" height="8" fill="#ff00ff" stroke="#00ffff"/>'
    '<circle cx="32" cy="48" r="4" fill="#ffff00"/>'
    "<desc>{label}</desc></svg>\n"
)
STYLE: dict[str, Any] = {
    "canvas": {"width": WIDTH, "height": HEIGHT},
    "anchors": {
        "head_pivot": {"x": 32, "y": 40},
        "eyes": {"x": 32, "y": 20},
        "mouth": {"x": 32, "y": 30},
    },
    "colours": {
        "skin": {"light": "#f6d7c3", "tan": "#d9a066"},
        "hair": {"black": "#222222", "red": "#b5462f"},
        "outfit": {"green": "#2e8b57", "navy": "#1f2f5c"},
    },
    "outfit": ["bottom", "top"],
}
MOUTHS = ("a", "b", "c", "d", "e", "f", "g", "h", "x")
PARTS = (
    "body/slim",
    "body/broad",
    "face/round",
    "face/square",
    "hair/bun/back",
    "hair/bun/front",
    "hair/short/front",
    "eyes/dot/open",
    "eyes/dot/closed",
    "eyes/round/open",
    "eyes/round/closed",
    "brows/arched",
    "brows/straight",
    *(f"mouth/simple/{shape}" for shape in MOUTHS),
    *(f"mouth/wide/{shape}" for shape in MOUTHS),
    "outfit/bottom/skirt",
    "outfit/bottom/trousers",
    "outfit/top/hoodie",
    "outfit/top/shirt",
    "accessories/body/scarf",
    "accessories/eyes/glasses",
    "accessories/head/cap",
)
VOICE = {"engine": "speech", "model": "kokoro", "voice": "af_heart"}


def part(label: str, width: int = WIDTH, height: int = HEIGHT) -> str:
    return PART.format(width=width, height=height, label=label)


def write_style(parts: Path, name: str) -> Path:
    directory = parts / name
    directory.mkdir(parents=True)
    (directory / "style.yml").write_text(yaml.safe_dump(STYLE), encoding="utf-8")
    for relative in PARTS:
        path = directory / f"{relative}.svg"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(part(relative), encoding="utf-8")
    return directory


def recipe(**fields: Any) -> dict[str, Any]:
    return {
        "name": "Max",
        "voice": dict(VOICE),
        "style": "flat",
        "body": "slim",
        "skin": "tan",
        "face": "round",
        "hair": {"style": "bun", "colour": "red"},
        "eyes": "dot",
        "brows": "arched",
        "mouth": "simple",
        "outfit": {
            "bottom": {"part": "trousers", "colour": "navy"},
            "top": {"part": "hoodie", "colour": "green"},
        },
        "accessories": ["glasses", "cap"],
        **fields,
    }


def write_recipe(store: Path, character_id: str, document: dict[str, Any]) -> Path:
    directory = store / character_id
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "recipe.yml"
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    return path
