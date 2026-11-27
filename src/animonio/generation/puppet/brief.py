from typing import Annotated

from pydantic import ConfigDict, Field

from animonio.spec.models import Strict, Text, Voice

PSD_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*(/[a-z0-9]+(-[a-z0-9]+)*)*\.psd$"


class Brief(Strict):
    model_config = ConfigDict(title="Animonio puppet")

    name: Annotated[Text, Field(description="Display name of the character.")]
    voice: Annotated[Voice, Field(description="Default voice of the character.")]
    layers: Annotated[
        str,
        Field(
            pattern=PSD_PATTERN,
            description=(
                "Layered PSD of the character, one named layer per part, by its path in the "
                "character's directory."
            ),
        ),
    ]
    text: Annotated[
        Text | None, Field(description="The owner's notes on the character, kept in its input.")
    ] = None
