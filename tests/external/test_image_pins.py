import unittest
import urllib.request
from datetime import UTC, datetime

from animonio.maintenance.images.pins import find
from animonio.maintenance.images.pulls import notes
from animonio.maintenance.images.registry import build
from tests.repository import ROOT

TAGS = sorted({(pin.image.name, pin.image.tag) for pin in find(ROOT)})


class ImagePinTest(unittest.TestCase):
    def test_the_registry_of_every_pinned_image_tells_what_its_tag_holds(self) -> None:
        for name, tag in TAGS:
            with self.subTest(image=name, tag=tag):
                found = build(name, tag)
                self.assertRegex(found.digest, r"^sha256:[0-9a-f]{64}$")
                self.assertLess(found.published, datetime.now(UTC))

    def test_the_release_notes_of_every_pinned_image_exist(self) -> None:
        for address in sorted({notes(name, tag) for name, tag in TAGS}):
            with (
                self.subTest(address=address),
                urllib.request.urlopen(address, timeout=30) as answer,  # noqa: S310
            ):
                self.assertEqual(answer.status, 200)
