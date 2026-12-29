from collections.abc import Mapping, Sequence
from typing import Annotated, Literal

from pydantic import ConfigDict, Field

from animonio.character.figure.contract import RELAXED, SIDES, TWO_LEGGED, Kind, Skeleton, Turn
from animonio.spec.character import FilePath, Input
from animonio.spec.models import Id, Strict, Text, Voice

KIND = "3d"
BENT = {"Index": "index", "Middle": "middle", "Little": "little"}
FingerAngle = Annotated[float, Field(ge=0, le=90)]
ThumbAngle = Annotated[float, Field(ge=0, le=35)]
Groups = list[Id]


class Expression(Strict):
    brows: Annotated[
        Id | None,
        Field(description="Name of a shape key under brows/; null keeps the brows neutral."),
    ] = None
    eyes: Annotated[
        Literal["open", "half", "closed", "wide"],
        Field(description="How far the eyes are open between two blinks."),
    ] = "open"
    mouth: Annotated[
        Id | None,
        Field(
            description=(
                "Name of a shape key under mouth/, shown while silent; null relaxes the mouth."
            )
        ),
    ] = None

    @property
    def shapes(self) -> tuple[str, ...]:
        eyes = None if self.eyes == "open" else self.eyes
        named = {"brows": self.brows, "eyes": eyes, "mouth": self.mouth}
        return tuple(f"{field}/{name}" for field, name in named.items() if name is not None)


class Hand(Strict):
    thumb: Annotated[ThumbAngle, Field(description="Degrees the thumb turns across the palm.")]
    index: Annotated[
        FingerAngle, Field(description="Degrees each joint of the index finger bends.")
    ]
    middle: Annotated[
        FingerAngle, Field(description="Degrees each joint of the middle finger bends.")
    ]
    little: Annotated[
        FingerAngle, Field(description="Degrees each joint of the little finger bends.")
    ]


def bent(hand: Hand, side: str) -> dict[str, Turn]:
    sign = -1 if side == "left" else 1
    turns: dict[str, Turn] = {f"{side}Thumb": (0, sign * hand.thumb, 0, 0)}
    for finger, field in BENT.items():
        for joint in (1, 2):
            turns[f"{side}{finger}{joint}"] = (0, 0, sign * getattr(hand, field), 0)
    return turns


def standing(skeleton: Skeleton, hands: Mapping[str, Hand]) -> dict[str, Turn]:
    """Returns how the limbs hang while nothing moves them, with relaxed hands where it has any."""
    relaxed = [hands[RELAXED]] if skeleton.hand_shapes else []
    fingers = (bent(hand, side) for hand in relaxed for side in SIDES)
    return skeleton.stance | {bone: turn for turns in fingers for bone, turn in turns.items()}


class Sound(Strict):
    file: Annotated[
        FilePath, Field(description="WAV file in the folder of the character, below sounds/.")
    ]
    source: Annotated[Text, Field(description="Where the sound comes from.")]
    license: Annotated[Text, Field(description="License that it may be used under.")]


class Prop(Strict):
    hand: Annotated[Id, Field(description="Hand shape that holds it.")]


class Definition(Strict):
    model_config = ConfigDict(title="Animonio 3D character")

    name: Annotated[Text, Field(description="Display name of the character.")]
    kind: Annotated[Literal["3d"], Field(description="Always 3d.")]
    skeleton: Annotated[
        Kind,
        Field(description="Contract that its model fulfils, two-legged or four-legged."),
    ] = TWO_LEGGED
    input: Annotated[
        Input, Field(description="What the model was made from, such as a description.")
    ]
    voice: Annotated[
        Voice | None,
        Field(description="Default voice of the character; null for one that never speaks."),
    ] = None
    expressions: Annotated[
        dict[Id, Expression], Field(description="Brows, eyes, and resting mouth by name.")
    ]
    hands: Annotated[
        dict[Id, Hand],
        Field(description="Bends of the fingers by name; only for a two-legged character."),
    ] = {}
    props: Annotated[
        dict[Id, Prop],
        Field(
            description=(
                "Things that it can hold, by the name of their file in model/props/; only for a "
                "two-legged character."
            )
        ),
    ] = {}
    sounds: Annotated[
        dict[Id, Sound], Field(description="Sounds that the character can make, by name.")
    ] = {}


class Outfit(Strict):
    shows: Annotated[Groups, Field(description="Groups shown besides the ones of always.")]
    covers: Annotated[
        Groups, Field(description="Groups of wears that disappear under the outfit.")
    ] = []
    accessories: Annotated[Groups, Field(description="Accessories that belong to the outfit.")]


class Accessory(Strict):
    shows: Annotated[Groups, Field(description="Groups the accessory adds.")]
    hides: Annotated[Groups, Field(description="Groups that disappear under the accessory.")]


class Wardrobe(Strict):
    model_config = ConfigDict(title="Animonio outfits")

    always: Annotated[Groups, Field(description="Groups that every outfit shows.")]
    wears: Annotated[
        Groups,
        Field(description="Things that it always wears, such as a watch, unless covered."),
    ] = []
    outfits: Annotated[
        dict[Id, Outfit],
        Field(min_length=1, description="Outfits by name; the first is worn unless one is named."),
    ]
    accessories: Annotated[dict[Id, Accessory], Field(description="Accessories by name.")]

    def worn(self, outfit: str, accessories: Sequence[str] | None) -> frozenset[str]:
        """Args:
        outfit: the name of an outfit.
        accessories: the names of the accessories; None for those that belong to the outfit.

        Returns the groups that show.
        """
        chosen = self.outfits[outfit]
        names = chosen.accessories if accessories is None else accessories
        added = [self.accessories[name] for name in names]
        shown = {*self.wears}.difference(chosen.covers).union(self.always, chosen.shows)
        shown = shown.union(*(one.shows for one in added))
        return frozenset(shown.difference(*(one.hides for one in added)))
