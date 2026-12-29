# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the things that the dummy can hold, along the axes of its empty leftGrip.

Args:
    output: The folder to write a GLB file for every thing to.
"""

import math
import sys
from pathlib import Path

import numpy as np
from build import STICK_RADIUS, Look, Section, add_object, loft, pill, save, start

FLYING = np.array([-0.5, -math.sqrt(0.75), 0.0])
ACROSS = (math.sqrt(0.75), -0.5, 0.0)


def flag() -> None:
    """A stick towards the thumb, and a pennant that flies outwards and towards the fingers."""
    ends = (np.array([0.0, 0.0, -0.05]), np.array([0.0, 0.0, 0.225]))
    stick = pill(*ends, STICK_RADIUS, "")
    shares = np.linspace(0, 1, 9)
    path = [
        np.array([0.0, 0.0, 0.180 - 0.01 * share])
        + FLYING * 0.17 * share
        + np.array(ACROSS) * 0.008 * math.sin(2 * math.pi * share)
        for share in shares
    ]
    radii = [(0.045 - 0.041 * share, 0.003) for share in shares]
    cloth = loft(path, radii, Section(sides=12, up=ACROSS, power=5.0), lambda _: {})
    add_object(Look("flag-stick", "flag", "joint"), [stick])
    add_object(Look("flag-cloth", "flag", "coat"), [cloth])


def main(output: str) -> None:
    for prop in (flag,):
        start()
        prop()
        save(str(Path(output) / f"{prop.__name__}.glb"))


if __name__ == "__main__":
    main(sys.argv[1])
