from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from animonio.spec.generation import Brief

FRAMING = (
    "A full-body character seen from the front, standing upright with the arms relaxed at the "
    "sides, eyes open, mouth closed, and a neutral expression, centred on a plain white "
    "background, with no text and no shadow."
)
REFERENCED = "Keep the character's look from the reference images."
KEEP = "the colours, the outlines, the framing, and the plain white background"
EYES = (
    "Close the character's eyes fully, as in a blink. "
    f"Keep everything else exactly the same: the mouth, the pose, {KEEP}."
)
SHAPES = {
    "a": "closed with the lips pressed together, as for the sounds M, B, and P",
    "b": "slightly open with the teeth together, as for most consonants such as K, S, and T",
    "c": "open, as for the vowels in men and bat",
    "d": "wide open, as for the vowel in father",
    "e": "slightly rounded, as for the vowels in off and bird",
    "f": "puckered, as for the sounds in you, show, and way",
    "g": "with the upper teeth touching the lower lip, as for the sounds F and V",
    "h": "open with the tongue raised behind the upper teeth, as for a long L",
    "x": "closed and relaxed, at rest",
}
ENDINGS = (".", "!", "?")


def sentence(text: str) -> str:
    stripped = text.strip()
    return stripped if stripped.endswith(ENDINGS) else f"{stripped}."


def candidate(brief: Brief) -> str:
    parts = [sentence(brief.description), sentence(f"Style: {brief.style.strip()}"), FRAMING]
    if brief.references:
        parts.append(REFERENCED)
    return " ".join(parts)


def mouth(shape: str) -> str:
    return (
        f"Change only the mouth: make it {SHAPES[shape]}. "
        f"Keep everything else exactly the same: the eyes, the pose, {KEEP}."
    )


def pose(action: str) -> str:
    return (
        f"Change only the body pose so that the character {action.strip().rstrip('.')}. "
        "Keep the head, the face, the eyes, and the mouth exactly where they are and unchanged, "
        f"and keep {KEEP}."
    )
