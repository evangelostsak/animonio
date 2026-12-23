from typing import Annotated, Literal

from pydantic import ConfigDict, Field

from animonio.spec.character import Sha256
from animonio.spec.models import Id, Name, Strict, Text

NODE_PATTERN = r"^[0-9]+(:[0-9]+)*$"

Node = Annotated[str, Field(pattern=NODE_PATTERN)]
Kind = Literal["text", "integer", "number", "image", "audio"]


class Target(Strict):
    node: Annotated[Node, Field(description="Id of the node in the API-format graph.")]
    input: Annotated[Name, Field(description="Name of the node input that the value replaces.")]


class Input(Strict):
    description: Annotated[Text, Field(description="What the value controls.")]
    type: Annotated[
        Kind,
        Field(
            description=(
                "text, integer, number, image, or audio; an image or audio is a local file that "
                "is uploaded to ComfyUI and named in the targets."
            )
        ),
    ]
    targets: Annotated[
        list[Target],
        Field(min_length=1, description="Node inputs that receive the value."),
    ]


class Output(Strict):
    description: Annotated[Text, Field(description="What the images show.")]
    node: Annotated[Node, Field(description="Id of the SaveImage node that saves the images.")]


class Declaration(Strict):
    model_config = ConfigDict(title="Animonio workflow")

    description: Annotated[Text, Field(description="What the workflow makes.")]
    models: Annotated[
        dict[Name, Sha256],
        Field(
            min_length=1,
            description="SHA-256 digest of every model file the graph loads, by its file name.",
        ),
    ]
    seed: Annotated[
        list[Target],
        Field(description="Node inputs that receive the seed; empty for a workflow without noise."),
    ]
    inputs: Annotated[
        dict[Id, Input],
        Field(description="Values the caller passes, by name; every one is required."),
    ]
    outputs: Annotated[
        dict[Id, Output],
        Field(min_length=1, description="Images the workflow saves, by name."),
    ]
