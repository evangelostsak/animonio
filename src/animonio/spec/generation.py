from typing import Annotated, Literal

from pydantic import ConfigDict, Field

from animonio.spec.character import FilePath, IdPath
from animonio.spec.models import Id, Name, Strict, Text, Voice
from animonio.spec.recipe import SUGGESTION_KIND, SUGGESTION_MODEL, SUGGESTION_SEED

Shape = Literal["g", "h", "x"]
MOST_CANDIDATES = 16


class Frame(Strict):
    width: Annotated[
        int,
        Field(
            ge=256,
            le=2048,
            multiple_of=16,
            description="Width of the candidates and every layer in pixels.",
        ),
    ]
    height: Annotated[
        int,
        Field(
            ge=256,
            le=2048,
            multiple_of=16,
            description="Height of the candidates and every layer in pixels.",
        ),
    ]


class Brief(Strict):
    model_config = ConfigDict(title="Animonio character generation")

    name: Annotated[Text, Field(description="Display name of the character.")]
    voice: Annotated[Voice, Field(description="Default voice of the character.")]
    description: Annotated[Text, Field(description="What the character looks like.")]
    style: Annotated[Text, Field(description="How the character is drawn.")]
    references: Annotated[
        list[FilePath],
        Field(
            max_length=3,
            description=(
                "Reference images, such as sketches, photos, or existing art, by their path "
                "in the character's directory."
            ),
        ),
    ] = []
    canvas: Annotated[Frame, Field(description="Size of the candidates and every layer.")]
    candidates: Annotated[
        int,
        Field(ge=1, le=MOST_CANDIDATES, description="Number of candidate base images to draw."),
    ]
    mouths: Annotated[
        list[Shape], Field(description="Extended mouth shapes to make besides A to F.")
    ] = []
    poses: Annotated[
        dict[Id, Text],
        Field(description="Poses to make, by name, each with what the character does in it."),
    ] = {}
    text: Annotated[
        Text | None,
        Field(description="The owner's words that the assistant turned into this brief."),
    ] = None


class GenerationSuggestion(Strict):
    model_config = ConfigDict(title="Animonio generation suggestion")

    kind: Annotated[Literal["generation"], Field(description=SUGGESTION_KIND)]
    model: Annotated[Name, Field(description=SUGGESTION_MODEL)]
    seed: Annotated[int, Field(ge=0, description=SUGGESTION_SEED)]
    generation: Annotated[
        Brief, Field(description="The suggested brief, which accept writes to generation.yml.")
    ]


class Candidate(Strict):
    seed: Annotated[int, Field(ge=0, description="Seed the candidate was drawn with.")]
    workflow: Annotated[IdPath, Field(description="Workflow that drew the candidate.")]
    prompt: Annotated[Text, Field(description="Prompt the candidate was drawn from.")]


class Box(Strict):
    left: Annotated[int, Field(ge=0, description="Left edge in pixels.")]
    top: Annotated[int, Field(ge=0, description="Top edge in pixels.")]
    right: Annotated[int, Field(ge=0, description="Right edge in pixels, past the last column.")]
    bottom: Annotated[int, Field(ge=0, description="Bottom edge in pixels, past the last row.")]


class Regions(Strict):
    eyes: Annotated[Box, Field(description="Area that the eye layers cover.")]
    mouth: Annotated[Box, Field(description="Area that the mouth layers cover.")]


class Draft(Strict):
    model_config = ConfigDict(title="Animonio character draft")

    candidates: Annotated[
        list[Candidate],
        Field(min_length=1, description="Every candidate base image, candidate 1 first."),
    ]
    base: Annotated[
        int | None, Field(ge=1, description="Number of the picked candidate; null until a pick.")
    ] = None
    regions: Annotated[
        Regions | None,
        Field(description="Eye and mouth regions found on the base; null until every layer."),
    ] = None
