import json
import tempfile
import unittest
from pathlib import Path

from animonio.stages.captions.align import Word
from animonio.stages.compose.inputs import ComposeError, shapes, words


class InputsTest(unittest.TestCase):
    work: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.work = Path(workspace.name)
        (self.work / "cues").mkdir()

    def write(self, relative: str, text: str) -> Path:
        path = self.work / relative
        path.write_text(text, encoding="utf-8")
        return path


class ShapesTest(InputsTest):
    def test_reads_the_start_and_shape_of_every_cue(self) -> None:
        cues = [{"start": 0.0, "end": 0.4, "shape": "X"}, {"start": 0.4, "end": 0.9, "shape": "G"}]
        self.write("cues/l01.json", json.dumps({"rhubarb": "1.14.0", "cues": cues}))
        self.assertEqual(shapes(self.work, "l01"), ((0.0, "X"), (0.4, "G")))

    def test_a_missing_cue_file_asks_for_animonio_lipsync(self) -> None:
        with self.assertRaises(ComposeError) as raised:
            shapes(self.work, "l01")
        self.assertEqual(
            str(raised.exception),
            f"line l01: no mouth cues at {self.work / 'cues' / 'l01.json'}; "
            "run animonio lipsync first",
        )

    def test_a_file_without_mouth_cues_asks_for_animonio_lipsync_again(self) -> None:
        for text in ("not json", '{"cues": [{"start": 0, "shape": "Z"}]}', "{}"):
            with self.subTest(text=text):
                path = self.write("cues/l01.json", text)
                with self.assertRaises(ComposeError) as raised:
                    shapes(self.work, "l01")
                self.assertEqual(
                    str(raised.exception),
                    f"line l01: {path} holds no mouth cues; run animonio lipsync again",
                )


class WordsTest(InputsTest):
    def test_reads_the_timed_words_of_the_named_lines(self) -> None:
        timed = {
            "l01": {"heard": "hi", "words": [{"text": "Hi", "start": 0.1, "end": 0.4}]},
            "l02": {"words": []},
            "l03": {"words": [{"text": "Bye", "start": 0.0, "end": 0.5}]},
        }
        self.write("words.json", json.dumps(timed))
        self.assertEqual(
            words(self.work, ["l01", "l02"]), {"l01": [Word("Hi", 0.1, 0.4)], "l02": []}
        )

    def test_lines_without_word_timings_ask_for_animonio_captions(self) -> None:
        self.write("words.json", json.dumps({"l02": {"words": []}}))
        for work, named in ((self.work, "l01, l03"), (self.work / "cues", "l01, l02, l03")):
            with self.subTest(work=work):
                with self.assertRaises(ComposeError) as raised:
                    words(work, ["l01", "l02", "l03"])
                self.assertEqual(
                    str(raised.exception),
                    f"no word timings in {work / 'words.json'} for {named}; "
                    "run animonio captions first",
                )

    def test_a_file_without_word_timings_asks_for_animonio_captions_again(self) -> None:
        for text in ("[]", '{"l01": {"words": [{"text": "Hi"}]}}'):
            with self.subTest(text=text):
                path = self.write("words.json", text)
                with self.assertRaises(ComposeError) as raised:
                    words(self.work, ["l01"])
                self.assertEqual(
                    str(raised.exception),
                    f"{path} holds no word timings; run animonio captions again",
                )
