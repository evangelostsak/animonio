from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from animonio.character.figure.glb import Point
    from animonio.spec.models import CharacterElement, Place

    type Ground = tuple[float, float]

POSITION: Point = (0, 1.0, 3.03)
TARGET: Point = (0, 0.6, 0)
FOV = 26
VIEW = {"position": POSITION, "target": TARGET, "fov": FOV}
VIEWER = (POSITION[0], POSITION[2])
NEAR = 2.2
HALF = math.tan(math.radians(FOV / 2))
FAR = math.dist(POSITION, TARGET)
UP, AWAY = (TARGET[1] - POSITION[1]) / FAR, (TARGET[2] - POSITION[2]) / FAR


@dataclass(frozen=True)
class Space:
    """The space that the 3D characters of a scene share, with the front line across its origin.

    Args:
    aspect: how many times as wide as high the video is.
    """

    aspect: float

    def distance(self, depth: float) -> float:
        """Returns how far before the camera the middle of a character is, in metres."""
        return (TARGET[1] - POSITION[1]) * UP + (-depth - POSITION[2]) * AWAY

    def height(self, depth: float) -> float:
        """Returns how much the video shows from top to bottom there, in metres."""
        return 2 * HALF * self.distance(depth)

    def ground(self, x: float, depth: float) -> Ground:
        """Args:
        x: how far across the video the middle of a character is, from 0 to 1.
        depth: how far behind the front line it stands, in metres.

        Returns where it stands, in metres to the right and towards the viewer.
        """
        return (x - 0.5) * self.aspect * self.height(depth), -depth

    def stand(self, spot: Place | CharacterElement, depth: float) -> Ground:
        """Args:
        spot: a place of the project, across the video or in metres.
        depth: how far behind the front line it is, in metres.
        """
        if spot.across is not None:
            return spot.across, -depth
        return self.ground(cast("float", spot.x), depth)  # pragma: no mutate

    def ray(self, x: float, y: float) -> Point:
        """Returns the way from the camera to a point of the picture, 1 m along its axis."""
        across, down = (2 * x - 1) * self.aspect * HALF, (1 - 2 * y) * HALF
        return across, UP - down * AWAY, AWAY + down * UP

    def behind(self, x: float, y: float, depth: float) -> Point:
        """Returns the point that is seen there in the picture at a depth."""
        across, up, away = self.ray(x, y)
        along = (-depth - POSITION[2]) / away
        return across * along, POSITION[1] + up * along, -depth

    def before(self, x: float, y: float) -> Point:
        """Returns where an image or a text is for a character: between it and the viewer."""
        across, up, away = self.ray(x, y)
        return across * NEAR, POSITION[1] + up * NEAR, POSITION[2] + away * NEAR
