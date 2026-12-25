import itertools
import math

import numpy as np

from animonio.spec.models import Place
from animonio.stages.compose.acting.space import NEAR, VIEW, VIEWER, Space
from tests.unit.character.figure.action.test_rig import CloseTest

WIDE = Space(16 / 9)
CAMERA = np.array([0, 1.0, 3.03])
TARGET = np.array([0, 0.6, 0])


def seen(aspect: float, point: tuple[float, float, float]) -> tuple[float, float, float]:
    """Returns where a camera shows a point, from 0 to 1, and how far before it the point is."""
    ahead = (TARGET - CAMERA) / np.linalg.norm(TARGET - CAMERA)
    right = np.cross(ahead, [0, 1, 0])
    right /= np.linalg.norm(right)
    up = np.cross(right, ahead)
    way = np.array(point) - CAMERA
    far = float(way @ ahead)
    half = far * math.tan(math.radians(13))
    across, high = float(way @ right) / (half * aspect), float(way @ up) / half
    return (1 + across) / 2, (1 - high) / 2, far


class SpaceTest(CloseTest):
    def test_the_view_shows_1_4_metres_from_slightly_above(self) -> None:
        self.assertEqual(VIEW, {"position": (0, 1.0, 3.03), "target": (0, 0.6, 0), "fov": 26})
        self.assertEqual(VIEWER, (0, 3.03))
        self.assertAlmostEqual(WIDE.height(0), 1.411, places=3)

    def test_a_character_stands_where_the_picture_says_and_shrinks_with_its_depth(self) -> None:
        for aspect, x, depth in itertools.product((16 / 9, 0.5), (0, 0.3, 0.5, 1.5), (-1, 0, 4)):
            with self.subTest(aspect=aspect, x=x, depth=depth):
                space = Space(aspect)
                right, towards = space.ground(x, depth)
                self.assertEqual(towards, -depth)
                across, _, far = seen(aspect, (right, 0.6, towards))
                self.assertAlmostEqual(across, x)
                self.assertAlmostEqual(space.distance(depth), far)
                self.assertAlmostEqual(space.height(depth), 2 * far * math.tan(math.radians(13)))
        self.assertGreater(WIDE.height(3), 1.9 * WIDE.height(0))

    def test_a_place_is_across_the_picture_or_in_metres(self) -> None:
        self.assertEqual(WIDE.stand(Place(x=0.8), 2), WIDE.ground(0.8, 2))
        self.assertEqual(WIDE.stand(Place(across=-3), 2), (-3, -2))
        self.assertEqual(WIDE.stand(Place(across=0), 2), (0, -2))

    def test_a_point_behind_the_picture_is_seen_there(self) -> None:
        for x, y, depth in ((0.5, 0.5, 0), (0.1, 0.8, 2), (0.9, 0.2, -1)):
            with self.subTest(x=x, y=y, depth=depth):
                point = WIDE.behind(x, y, depth)
                self.assertEqual(point[2], -depth)
                self.assert_close(seen(WIDE.aspect, point)[:2], (x, y))

    def test_an_image_is_between_the_viewer_and_the_characters(self) -> None:
        for x, y in ((0.5, 0.5), (0.1, 0.8), (0.9, 0.2)):
            with self.subTest(x=x, y=y):
                self.assert_close(seen(WIDE.aspect, WIDE.before(x, y)), (x, y, NEAR))
