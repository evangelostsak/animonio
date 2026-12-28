from typing import Annotated, Literal

from pydantic import ConfigDict, Field, JsonValue

from animonio.spec.models import CHARACTER_ID_PATTERN, Name, Strict, Text, Voice

SHA256_PATTERN = r"^[0-9a-f]{64}$"
FILE_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*(/[a-z0-9]+(-[a-z0-9]+)*)*\.[a-z0-9]+$"
ID_PATH_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*(/[a-z0-9]+(-[a-z0-9]+)*)?$"

Sha256 = Annotated[str, Field(pattern=SHA256_PATTERN)]
FilePath = Annotated[str, Field(pattern=FILE_PATTERN)]
IdPath = Annotated[str, Field(pattern=ID_PATH_PATTERN)]
Input = Annotated[dict[Name, JsonValue], Field(min_length=1)]
Kind = Literal["recipe", "generated", "puppet", "portrait"]
LayerFormat = Literal["svg", "png", "webp"]


class Point(Strict):
    x: Annotated[
        float, Field(ge=0, description="Distance from the left edge of the canvas in pixels.")
    ]
    y: Annotated[
        float, Field(ge=0, description="Distance from the top edge of the canvas in pixels.")
    ]


class Canvas(Strict):
    width: Annotated[int, Field(gt=0, le=8192, description="Width of every layer in pixels.")]
    height: Annotated[int, Field(gt=0, le=8192, description="Height of every layer in pixels.")]


class Anchors(Strict):
    head_pivot: Annotated[Point, Field(description="Point the head turns and tilts around.")]
    eyes: Annotated[Point, Field(description="Centre between the eyes.")]
    mouth: Annotated[Point, Field(description="Centre of the mouth.")]


class ModelVersion(Strict):
    name: Annotated[Name, Field(description="Model that made layers of the character.")]
    version: Annotated[Name, Field(description="Exact version or revision of the model.")]


class Made(Strict):
    workflow: Annotated[IdPath, Field(description="Workflow that made the layer.")]
    prompt: Annotated[Text, Field(description="Prompt or instruction the workflow ran with.")]
    seed: Annotated[int, Field(ge=0, description="Seed the workflow ran with.")]


class Provenance(Strict):
    models: Annotated[list[ModelVersion], Field(description="Models that made the layers.")] = []
    seeds: Annotated[
        list[Annotated[int, Field(ge=0)]], Field(description="Seeds the models ran with.")
    ] = []
    workflows: Annotated[
        dict[IdPath, Sha256],
        Field(description="SHA-256 digest of every generation workflow by id."),
    ] = {}
    layers: Annotated[
        dict[IdPath, Made],
        Field(description="Workflow, prompt, and seed that made each generated layer, by layer."),
    ] = {}


class Definition(Strict):
    model_config = ConfigDict(title="Animonio character")

    name: Annotated[Text, Field(description="Display name of the character.")]
    kind: Annotated[Kind, Field(description="How the character was made.")]
    input: Annotated[
        Input,
        Field(description="Creation input, such as the recipe or the description and references."),
    ]
    voice: Annotated[Voice, Field(description="Default voice of the character.")]
    canvas: Annotated[Canvas, Field(description="Size that every layer shares.")]
    layer_format: Annotated[LayerFormat, Field(description="File type of every layer.")]
    anchors: Annotated[Anchors, Field(description="Registration points on the canvas.")]
    provenance: Annotated[
        Provenance, Field(description="Models, seeds, and workflows that made the layers.")
    ] = Provenance()


class ModelSource(Strict):
    blender: Annotated[Text, Field(description="Blender release that built the model.")]
    scripts: Annotated[
        dict[Text, Sha256],
        Field(min_length=1, description="SHA-256 digest of every script in model/ by its name."),
    ]


class Manifest(Strict):
    model_config = ConfigDict(title="Animonio frozen character")

    character: Annotated[
        str, Field(pattern=CHARACTER_ID_PATTERN, description="Id of the frozen character.")
    ]
    version: Annotated[int, Field(ge=1, description="Frozen version, such as 2 for max@v2.")]
    animonio: Annotated[Name, Field(description="Animonio version that froze the character.")]
    input: Annotated[Input, Field(description="Creation input, copied from character.yml.")]
    provenance: Annotated[
        Provenance, Field(description="Models, seeds, and workflows, copied from character.yml.")
    ]
    model: Annotated[
        ModelSource | None,
        Field(description="What built a 3D character; null for every other kind."),
    ] = None
    files: Annotated[
        dict[FilePath, Sha256],
        Field(min_length=1, description="SHA-256 digest of every frozen file by its path."),
    ]
