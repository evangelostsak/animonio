from typing import Annotated, Literal

from pydantic import ConfigDict, Field

from animonio.spec.character import Anchors, Canvas
from animonio.spec.models import Id, Name, Strict, Text, Voice

COLOUR_PATTERN = r"^#[0-9a-f]{6}$"
SUGGESTION_KIND = "What the suggestion is."
SUGGESTION_MODEL = "Ollama model that wrote the suggestion."
SUGGESTION_SEED = "Seed of the first answer; every further answer adds one."

Colour = Annotated[str, Field(pattern=COLOUR_PATTERN)]
Palette = Annotated[dict[Id, Colour], Field(min_length=1)]


class Hair(Strict):
    style: Annotated[Id, Field(description="Hair style, a folder under hair/ of the style.")]
    colour: Annotated[Id, Field(description="Colour from the hair palette of the style.")]


class Garment(Strict):
    part: Annotated[
        Id, Field(description="Outfit part, a file in the folder of its slot under outfit/.")
    ]
    colour: Annotated[Id, Field(description="Colour from the outfit palette of the style.")]


class Recipe(Strict):
    model_config = ConfigDict(title="Animonio character recipe")

    name: Annotated[Text, Field(description="Display name of the character.")]
    voice: Annotated[Voice, Field(description="Default voice of the character.")]
    style: Annotated[Id, Field(description="Style, a folder of the parts library.")]
    body: Annotated[Id, Field(description="Body type, a file under body/ of the style.")]
    skin: Annotated[Id, Field(description="Skin tone from the skin palette of the style.")]
    face: Annotated[Id, Field(description="Face shape, a file under face/ of the style.")]
    hair: Annotated[Hair, Field(description="Hair style and colour.")]
    eyes: Annotated[Id, Field(description="Eyes, a folder under eyes/ of the style.")]
    brows: Annotated[Id, Field(description="Brows, a file under brows/ of the style.")]
    mouth: Annotated[Id, Field(description="Mouth style, a folder under mouth/ of the style.")]
    outfit: Annotated[
        dict[Id, Garment],
        Field(min_length=1, description="Part and colour for every outfit slot of the style."),
    ]
    accessories: Annotated[
        list[Id], Field(description="Accessories, files in a layer folder under accessories/.")
    ] = []
    text: Annotated[
        Text | None,
        Field(description="The owner's words that the assistant turned into this recipe."),
    ] = None


class RecipeSuggestion(Strict):
    model_config = ConfigDict(title="Animonio recipe suggestion")

    kind: Annotated[Literal["recipe"], Field(description=SUGGESTION_KIND)]
    model: Annotated[Name, Field(description=SUGGESTION_MODEL)]
    seed: Annotated[int, Field(ge=0, description=SUGGESTION_SEED)]
    recipe: Annotated[
        Recipe, Field(description="The suggested recipe, which accept writes to recipe.yml.")
    ]


class Colours(Strict):
    skin: Annotated[Palette, Field(description="Skin tones by name.")]
    hair: Annotated[Palette, Field(description="Hair colours by name.")]
    outfit: Annotated[Palette, Field(description="Outfit colours by name.")]


class Style(Strict):
    model_config = ConfigDict(title="Animonio parts style")

    canvas: Annotated[Canvas, Field(description="Size of every part and every built layer.")]
    anchors: Annotated[Anchors, Field(description="Registration points of every built character.")]
    colours: Annotated[Colours, Field(description="Palettes that recipes pick colours from.")]
    outfit: Annotated[
        list[Id],
        Field(
            min_length=1, description="Outfit slots, each a folder under outfit/, drawn in order."
        ),
    ]
