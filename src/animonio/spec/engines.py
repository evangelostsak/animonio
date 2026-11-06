from typing import Annotated

from pydantic import ConfigDict, Field

from animonio.spec.models import Id, Name, Strict

URL_PATTERN = r"^http://[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[^\s?#]*)?$"


class Engine(Strict):
    url: Annotated[
        str,
        Field(
            pattern=URL_PATTERN,
            description="Base URL of the engine, which the path /v1/audio/speech is appended to.",
        ),
    ]
    timeout: Annotated[
        float, Field(gt=0, le=3600, description="Seconds one take may take before the run fails.")
    ]
    models: Annotated[
        dict[Name, Name],
        Field(min_length=1, description="Engine model id for each model name that voices use."),
    ]


class Engines(Strict):
    model_config = ConfigDict(title="Animonio engines")

    engines: Annotated[
        dict[Id, Engine],
        Field(min_length=1, description="Speech engines by the id that voices name."),
    ]
