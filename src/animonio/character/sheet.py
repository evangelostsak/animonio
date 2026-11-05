from __future__ import annotations

import base64
from typing import TYPE_CHECKING
from xml.sax.saxutils import escape

if TYPE_CHECKING:
    from animonio.character.load import Character

COLUMNS = 6
MEDIA_TYPES = {"svg": "image/svg+xml", "png": "image/png", "webp": "image/webp"}


def layer_id(name: str) -> str:
    return "layer-" + name.replace("/", "-")


def group(character: Character, prefix: str) -> list[str]:
    return [name for name in character.layers if name.startswith(prefix)]


def cells(character: Character) -> list[tuple[str, list[str]]]:
    rest = "mouth/x" if "mouth/x" in character.layers else "mouth/a"
    face = ["head", "eyes-open"]
    mouths = group(character, "mouth/")
    poses = group(character, "poses/")
    brows = group(character, "brows/")
    return [
        *(
            (f"mouth {name.removeprefix('mouth/').upper()}", ["body", *face, name])
            for name in mouths
        ),
        ("eyes open", ["body", *face, rest]),
        ("eyes closed", ["body", "head", "eyes-closed", rest]),
        *((f"pose {name.removeprefix('poses/')}", [name, *face, rest]) for name in poses),
        *((f"brows {name.removeprefix('brows/')}", ["body", *face, name, rest]) for name in brows),
    ]


def render(character: Character) -> str:
    canvas = character.definition.canvas
    width, height = canvas.width, canvas.height
    gap, label = width // 16, height // 10
    entries = cells(character)
    rows = -(-len(entries) // COLUMNS)
    sheet_width = COLUMNS * (width + gap) + gap
    sheet_height = rows * (height + label + gap) + gap
    media = MEDIA_TYPES[character.definition.layer_format]
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {sheet_width} {sheet_height}">',
        f"<title>{escape(character.definition.name)}</title>",
        "<defs>",
    ]
    for name, path in character.layers.items():
        data = base64.b64encode(path.read_bytes()).decode()
        lines.append(
            f'<image id="{layer_id(name)}" width="{width}" height="{height}" '
            f'href="data:{media};base64,{data}"/>'
        )
    lines += ["</defs>", f'<rect width="{sheet_width}" height="{sheet_height}" fill="#ffffff"/>']
    for index, (title, names) in enumerate(entries):
        x = gap + index % COLUMNS * (width + gap)
        y = gap + index // COLUMNS * (height + label + gap)
        lines.append(f'<g transform="translate({x} {y})">')
        lines += [f'<use href="#{layer_id(name)}"/>' for name in names]
        lines.append(
            f'<text x="{width // 2}" y="{height + label * 3 // 4}" font-family="sans-serif" '
            f'font-size="{label // 2}" text-anchor="middle">{title}</text>'
        )
        lines.append("</g>")
    lines.append("</svg>")
    return "\n".join(lines) + "\n"
