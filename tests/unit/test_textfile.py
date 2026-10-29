import tempfile
import unittest
from pathlib import Path

from animonio import textfile


class TextFileTest(unittest.TestCase):
    def test_written_text_is_utf8_on_disk(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "note.txt"
            textfile.write(path, "Grüße 🎬\n")
            self.assertEqual(path.read_bytes(), "Grüße 🎬\n".encode())

    def test_read_decodes_utf8(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "note.txt"
            path.write_bytes("Grüße 🎬\n".encode())
            self.assertEqual(textfile.read(path), "Grüße 🎬\n")

    def test_encoding_is_utf8(self) -> None:
        self.assertEqual(textfile.ENCODING, "utf-8")
