from typing import Annotated, Literal

from pydantic import ConfigDict, Field

from animonio.character.figure.contract import TWO_LEGGED, Kind
from animonio.spec.models import Fraction, Id, Seconds, Strict

Touching = Literal[
    "leftFoot",
    "rightFoot",
    "leftFrontPaw",
    "rightFrontPaw",
    "leftHindPaw",
    "rightHindPaw",
    "hips",
]


class Angles(Strict):
    x: Annotated[
        float | None, Field(description="Degrees about the axis to the character's left.")
    ] = None
    y: Annotated[float | None, Field(description="Degrees about the upright axis.")] = None
    z: Annotated[
        float | None, Field(description="Degrees about the axis that points forwards.")
    ] = None
    twist: Annotated[float | None, Field(description="Degrees about the length of the bone.")] = (
        None
    )


class Shift(Strict):
    left: Annotated[float | None, Field(description="Leg lengths to the character's left.")] = None
    up: Annotated[float | None, Field(description="Leg lengths upwards.")] = None
    ahead: Annotated[float | None, Field(description="Leg lengths forwards.")] = None


class Pose(Strict):
    at: Annotated[Seconds, Field(description="Seconds from the start of the action.")]
    hips: Annotated[
        Shift | None, Field(description="How far the hips are from where they are at rest.")
    ] = None
    hands: Annotated[
        dict[Literal["left", "right"], Id],
        Field(description="Hand shape of the left and the right hand."),
    ] = {}
    turns: Annotated[dict[str, Angles], Field(description="Turn of each bone, by its name.")] = {}
    face: Annotated[
        dict[str, Fraction],
        Field(description="How strongly each shape key shows without an expression."),
    ] = {}


class Contact(Strict):
    bone: Annotated[Touching, Field(description="Foot, paw, or hips that touch the ground.")]
    starts: Annotated[Seconds, Field(description="Second in which it touches the ground.")]
    flat: Annotated[Seconds, Field(description="Second from which it rests on the ground.")]
    rises: Annotated[Seconds, Field(description="Second in which it begins to leave the ground.")]
    ends: Annotated[Seconds, Field(description="Second in which it has left the ground.")]
    left: Annotated[
        float,
        Field(description="Leg lengths to the left of its place at rest where a foot stands."),
    ] = 0
    ahead: Annotated[
        float, Field(description="Leg lengths before its place at rest where a foot stands.")
    ] = 0


class Action(Strict):
    model_config = ConfigDict(title="Animonio action")

    skeleton: Annotated[
        Kind, Field(description="Skeleton that it moves, two-legged or four-legged.")
    ] = TWO_LEGGED
    over: Annotated[
        bool,
        Field(
            description="Whether tail and ears play it on top of whatever else the character does."
        ),
    ] = False
    loop: Annotated[
        bool, Field(description="Whether it starts again instead of holding its last pose.")
    ]
    stays: Annotated[
        bool,
        Field(description="Whether it keeps its last pose in a scene instead of going to idle."),
    ] = False
    mirrored: Annotated[
        bool,
        Field(description="Whether a second half repeats the poses with left and right swapped."),
    ] = False
    seconds: Annotated[float, Field(gt=0, description="Length of the poses in seconds.")]
    speed: Annotated[
        float, Field(ge=0, description="Leg lengths the character moves forwards per second.")
    ] = 0
    contacts: Annotated[
        list[Contact], Field(description="When the feet and the hips touch the ground.")
    ]
    poses: Annotated[list[Pose], Field(min_length=1, description="Poses in the order of time.")]

    @property
    def length(self) -> float:
        return 2 * self.seconds if self.mirrored else self.seconds
