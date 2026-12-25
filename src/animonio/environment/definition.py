from typing import Annotated, Self

from pydantic import ConfigDict, Field, model_validator
from pydantic_core import PydanticCustomError

from animonio.spec.character import FilePath, ModelSource, Sha256
from animonio.spec.models import AfterEnd, Fraction, Id, Name, Strict, Text
from animonio.spec.recipe import Colour

MOST_METRES = 40

Metres = Annotated[float, Field(ge=-MOST_METRES, le=MOST_METRES)]
Extent = Annotated[float, Field(gt=0, le=MOST_METRES)]
Strength = Annotated[float, Field(ge=0, le=5)]


class Edges(Strict):
    left: Annotated[Extent, Field(description="Metres from the middle to the left edge.")]
    right: Annotated[Extent, Field(description="Metres from the middle to the right edge.")]
    back: Annotated[
        Extent, Field(description="Metres from the front line to the wall of the backdrop.")
    ]
    front: Annotated[
        Extent, Field(description="Metres that the ground reaches before the front line.")
    ]
    top: Annotated[Extent, Field(description="Height of the backdrop in metres.")]


class Ground(Strict):
    colour: Annotated[Colour, Field(description="Colour of the ground, under its picture.")]
    picture: Annotated[
        Id | None, Field(description="Picture that covers the ground; null means no picture.")
    ] = None
    tile: Annotated[
        Extent | None,
        Field(
            description=(
                "Width in metres of one copy of the picture, which then repeats; null stretches "
                "it over the whole ground."
            )
        ),
    ] = None


class Backdrop(Strict):
    colour: Annotated[Colour, Field(description="Colour of the wall at the back.")]
    picture: Annotated[
        Id | None,
        Field(description="Picture stretched over the whole wall; null means no picture."),
    ] = None


class Light(Strict):
    side: Annotated[
        float,
        Field(
            ge=-180,
            le=180,
            description=(
                "Where the sun stands, in degrees: 0 on the side of the viewer, 90 at the right, "
                "-90 at the left, 180 at the back."
            ),
        ),
    ]
    height: Annotated[
        float, Field(ge=15, le=90, description="How high the sun stands, in degrees.")
    ]
    colour: Annotated[Colour, Field(description="Colour of the sunlight.")]
    strength: Annotated[Strength, Field(description="Strength of the sunlight.")]
    sky: Annotated[Colour, Field(description="Colour of the light from above.")]
    bounce: Annotated[Colour, Field(description="Colour of the light that the ground throws up.")]
    fill: Annotated[Strength, Field(description="Strength of the light from above and below.")]
    shadow: Annotated[
        Fraction, Field(description="How dark the shadows on the ground are, from 0 to 1.")
    ]


class Spot(Strict):
    across: Annotated[Metres, Field(description="Metres to the right of the middle.")]
    depth: Annotated[Metres, Field(description="Metres behind the front line.")]


class Thing(Spot):
    model: Annotated[Id | None, Field(description="Model in models/ that it shows.")] = None
    picture: Annotated[Id | None, Field(description="Picture in pictures/ that it shows.")] = None
    clip: Annotated[Id | None, Field(description="Clip in clips/ that it shows.")] = None
    height: Annotated[
        Extent, Field(description="Height in metres that the model, picture, or clip is scaled to.")
    ]
    lift: Annotated[
        Annotated[float, Field(ge=0, le=MOST_METRES)],
        Field(description="Metres from the ground to its lower edge."),
    ] = 0.0
    turn: Annotated[
        float,
        Field(
            ge=-180,
            le=180,
            description="Degrees it is turned towards the right edge of the video.",
        ),
    ] = 0.0
    fps: Annotated[
        float | None,
        Field(gt=0, le=120, description="Frames per second of a clip that is a folder of frames."),
    ] = None
    after_end: Annotated[
        AfterEnd,
        Field(
            description=(
                "What follows when a clip ends before its scene: loop starts it again, and hold "
                "keeps its last frame."
            )
        ),
    ] = "loop"

    @model_validator(mode="after")
    def _shows_one_file(self) -> Self:
        if [self.model, self.picture, self.clip].count(None) != 2:  # noqa: PLR2004
            raise PydanticCustomError("one_file", "needs exactly one of model, picture, or clip")
        return self


class Environment(Strict):
    model_config = ConfigDict(title="Animonio environment")

    name: Annotated[Text, Field(description="Display name of the environment.")]
    edges: Annotated[Edges, Field(description="How far the environment reaches.")]
    ground: Annotated[Ground, Field(description="The flat ground, at the height 0.")]
    backdrop: Annotated[Backdrop, Field(description="The upright wall at the back edge.")]
    light: Annotated[Light, Field(description="The light on the characters and the models.")]
    places: Annotated[
        dict[Id, Spot], Field(description="Named places on the ground, for acts and the camera.")
    ] = {}
    things: Annotated[
        dict[Id, Thing], Field(description="Things that stand in the environment, by name.")
    ] = {}


class Generated(Strict):
    workflow: Annotated[Name, Field(description="File name of the workflow declaration.")]
    sha256: Annotated[Sha256, Field(description="SHA-256 digest of the workflow graph.")]
    models: Annotated[
        dict[Name, Sha256], Field(description="SHA-256 digest of every model file it loaded.")
    ]
    seed: Annotated[int, Field(ge=0, description="Seed it ran with.")]
    inputs: Annotated[
        dict[Id, str | int | float],
        Field(description="Values it ran with; an uploaded file is named after its digest."),
    ]


class Making(Strict):
    model_config = ConfigDict(title="Animonio record of a picture or clip")

    generated: Annotated[
        Generated | None, Field(description="The run of animonio generate that made it.")
    ] = None
    drawn: Annotated[
        Text | None, Field(description="Who or what made it, where no workflow did.")
    ] = None

    @model_validator(mode="after")
    def _has_one_source(self) -> Self:
        if (self.generated is None) == (self.drawn is None):
            raise PydanticCustomError("one_source", "needs exactly one of generated or drawn")
        return self


class Manifest(Strict):
    model_config = ConfigDict(title="Animonio frozen environment")

    environment: Annotated[Id, Field(description="Id of the frozen environment.")]
    version: Annotated[int, Field(ge=1, description="Frozen version, such as 2 for forest@v2.")]
    animonio: Annotated[Name, Field(description="Animonio version that froze the environment.")]
    models: Annotated[
        dict[Id, ModelSource], Field(description="What built each model, by its name.")
    ]
    made: Annotated[
        dict[FilePath, Making],
        Field(description="What made each picture and clip, by the path of its record."),
    ]
    files: Annotated[
        dict[FilePath, Sha256],
        Field(min_length=1, description="SHA-256 digest of every frozen file by its path."),
    ]
