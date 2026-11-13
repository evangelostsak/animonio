from typing import Annotated

from pydantic import ConfigDict, Field

from animonio.spec.models import Id, Name, Strict

URL_PATTERN = r"^http://[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[^\s?#]*)?$"


class Engine(Strict):
    url: Annotated[
        str,
        Field(
            pattern=URL_PATTERN,
            description=(
                "Base URL of the engine, which the API paths such as /v1/audio/speech "
                "are appended to."
            ),
        ),
    ]
    timeout: Annotated[
        float, Field(gt=0, le=3600, description="Seconds one take may take before the run fails.")
    ]
    models: Annotated[
        dict[Name, Name],
        Field(min_length=1, description="Engine model id for each model name that voices use."),
    ]


class Generation(Strict):
    url: Annotated[
        str,
        Field(
            pattern=URL_PATTERN,
            description=(
                "Base URL of the ComfyUI service, which the API paths such as /prompt "
                "are appended to."
            ),
        ),
    ]
    timeout: Annotated[
        float,
        Field(
            gt=0,
            le=86400,
            description=(
                "Seconds one generation job may take, from submitting the workflow "
                "to its last image, before the run fails."
            ),
        ),
    ]


class Transcription(Strict):
    engine: Annotated[Id, Field(description="Id of the engine that transcribes every take.")]
    model: Annotated[
        Name, Field(description="Model name, among that engine's models, that transcribes.")
    ]


class Engines(Strict):
    model_config = ConfigDict(title="Animonio engines")

    engines: Annotated[
        dict[Id, Engine],
        Field(min_length=1, description="Speech engines by the id that voices name."),
    ]
    transcription: Annotated[
        Transcription | None,
        Field(
            description=(
                "Engine and model that time the words of every take; "
                "null means animonio captions cannot run."
            )
        ),
    ] = None
    generation: Annotated[
        Generation | None,
        Field(
            description=(
                "ComfyUI service that runs image generation workflows; "
                "null means animonio generate cannot run."
            )
        ),
    ] = None
