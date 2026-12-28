from typing import Annotated

from pydantic import ConfigDict, Field

from animonio.character.figure.action.definition import Angles, Shift
from animonio.spec.models import Fraction, Id, Strict

Share = Annotated[float, Field(ge=0)]
Pause = Annotated[float, Field(ge=1, le=60)]


class Posture(Strict):
    hips: Annotated[
        Shift, Field(description="How far the hips are from where the action has them.")
    ] = Shift()
    turns: Annotated[
        dict[str, Angles],
        Field(description="Turn of each bone besides that of the action, by its name."),
    ] = {}


class Gait(Posture):
    pace: Annotated[
        float, Field(ge=0.4, le=1.5, description="How fast its steps follow each other; 1 is walk.")
    ] = 1.0
    stride: Annotated[
        float, Field(ge=0.4, le=1.3, description="How long its steps are; 1 is walk.")
    ] = 1.0


class Glances(Strict):
    every: Annotated[
        Pause, Field(description="Seconds between two glances for no reason, on average.")
    ]
    viewer: Annotated[Share, Field(description="How often such a glance is for the viewer.")] = 0.0
    others: Annotated[
        Share, Field(description="How often it is for another 3D character of the scene.")
    ] = 0.0
    around: Annotated[
        float, Field(gt=0, description="How often it goes to the left or the right, up or down.")
    ]
    ground: Annotated[
        Share, Field(description="How often it goes to the ground before its feet.")
    ] = 0.0


class Movements(Strict):
    every: Annotated[Pause, Field(description="Seconds between two small movements, on average.")]
    kinds: Annotated[
        dict[Id, Annotated[float, Field(gt=0)]],
        Field(min_length=1, description="How often it is each small movement, by its name."),
    ]


class Following(Strict):
    distance: Annotated[
        float,
        Field(
            gt=0,
            le=1.5,
            description=(
                "How near a companion stays to a character in the situation; 1 is the distance "
                "that the scene sets."
            ),
        ),
    ] = 1.0
    glances: Annotated[
        Share, Field(description="How often one of its glances is for that character.")
    ] = 1.0


class Situation(Strict):
    model_config = ConfigDict(title="Animonio situation")

    stand: Annotated[Posture, Field(description="How the character stands.")] = Posture()
    walk: Annotated[Gait, Field(description="How it walks.")] = Gait()
    sway: Annotated[
        float, Field(ge=0, le=10, description="Degrees that its trunk sways at most.")
    ] = 0.0
    tremble: Annotated[
        float,
        Field(ge=0, le=5, description="Degrees that its arms, or its trunk on four legs, tremble."),
    ] = 0.0
    wag: Annotated[
        float, Field(ge=0, le=45, description="Degrees that a tail wags to each side at most.")
    ] = 0.0
    face: Annotated[
        dict[str, Fraction],
        Field(description="How strongly each shape key shows without an expression."),
    ] = {}
    startle: Annotated[
        float, Field(ge=0, le=2, description="How strongly it reacts to a sound; 1 is as usual.")
    ] = 1.0
    glances: Annotated[Glances, Field(description="How it looks around.")]
    movements: Annotated[Movements, Field(description="Small movements while nothing is asked.")]
    following: Annotated[
        Following,
        Field(
            description=(
                "How a companion on four legs behaves while the character that it follows is in "
                "the situation."
            )
        ),
    ] = Following()
