import unittest

from hypothesis import given
from hypothesis import strategies as st

from animonio.stages.captions.align import (
    Aligned,
    Word,
    align,
    clamp,
    normal,
    script_words,
    spread,
)
from animonio.stages.speech.client import Heard

TEXT = st.lists(
    st.text(alphabet="abcXYZ,.!?-'", min_size=1, max_size=8), min_size=1, max_size=8
).map(" ".join)


def said(*words: tuple[str, float, float]) -> list[Heard]:
    return [Heard(word=word, start=start, end=end) for word, start, end in words]


@st.composite
def recognitions(draw: st.DrawFn) -> list[Heard]:
    texts = draw(st.lists(st.text(alphabet="abcxyz.", max_size=6), max_size=10))
    times = sorted(
        draw(
            st.lists(
                st.floats(min_value=-1, max_value=12),
                min_size=2 * len(texts),
                max_size=2 * len(texts),
            )
        )
    )
    return [
        Heard(word=f" {text}", start=times[2 * index], end=times[2 * index + 1])
        for index, text in enumerate(texts)
    ]


class NormalTest(unittest.TestCase):
    def test_words_compare_without_case_and_punctuation(self) -> None:
        for word, expected in (
            ("Max.", "max"),
            (" Max's", "maxs"),
            ("Grüße!", "grüsse"),
            ("42,", "42"),
            ("...", ""),
        ):
            with self.subTest(word=word):
                self.assertEqual(normal(word), expected)


class ScriptWordsTest(unittest.TestCase):
    def test_punctuation_on_its_own_joins_the_word_before_or_after_it(self) -> None:
        for text, expected in (
            ("Hi, I am Max.", ["Hi,", "I", "am", "Max."]),
            ("Wait - what?", ["Wait -", "what?"]),
            ("- Hello there", ["- Hello", "there"]),
            ("Well ... - so", ["Well ... -", "so"]),
            ("...", ["..."]),
            ("  spaced   out  ", ["spaced", "out"]),
        ):
            with self.subTest(text=text):
                self.assertEqual(script_words(text), expected)


class SpreadTest(unittest.TestCase):
    def test_words_share_a_span_evenly(self) -> None:
        self.assertEqual(
            spread(["can", "not"], 1.0, 2.0), [Word("can", 1.0, 1.5), Word("not", 1.5, 2.0)]
        )
        self.assertEqual(spread(["a"], 0.5, 0.5), [Word("a", 0.5, 0.5)])


class ClampTest(unittest.TestCase):
    def test_a_word_stays_inside_its_take(self) -> None:
        for word, expected in (
            (Word("a", 0.2, 0.4), Word("a", 0.2, 0.4)),
            (Word("a", -0.1, 0.4), Word("a", 0.0, 0.4)),
            (Word("a", 0.9, 1.4), Word("a", 0.9, 1.0)),
            (Word("a", 1.2, 1.4), Word("a", 1.0, 1.0)),
            (Word("a", 0.5, 0.3), Word("a", 0.5, 0.5)),
        ):
            with self.subTest(word=word):
                self.assertEqual(clamp(word, 1.0), expected)


class AlignTest(unittest.TestCase):
    def test_heard_words_time_the_script_words_in_its_spelling(self) -> None:
        self.assertEqual(
            align(
                "Hi, I am Max.",
                said((" hi", 0.0, 0.2), (" I", 0.25, 0.3), (" am", 0.35, 0.5), (" max!", 0.5, 0.9)),
                1.0,
            ),
            Aligned(
                (
                    Word("Hi,", 0.0, 0.2),
                    Word("I", 0.25, 0.3),
                    Word("am", 0.35, 0.5),
                    Word("Max.", 0.5, 0.9),
                ),
                0.0,
            ),
        )

    def test_a_misheard_word_keeps_its_time_and_counts_as_an_error(self) -> None:
        aligned = align(
            "Hi, I am Max.",
            said((" Hi,", 0, 0.2), (" I", 0.25, 0.3), (" am", 0.35, 0.5), (" Mac.", 0.5, 0.9)),
            1.0,
        )
        self.assertEqual(aligned.words[3], Word("Max.", 0.5, 0.9))
        self.assertEqual(aligned.word_error_rate, 0.25)

    def test_a_word_heard_as_several_spans_all_of_them(self) -> None:
        aligned = align(
            "It costs twenty-five euros.",
            said(
                (" It", 0.0, 0.1),
                (" costs", 0.1, 0.4),
                (" twenty", 0.4, 0.7),
                (" five", 0.7, 0.9),
                (" euros.", 0.9, 1.3),
            ),
            1.5,
        )
        self.assertEqual(aligned.words[2], Word("twenty-five", 0.4, 0.9))
        self.assertEqual(aligned.word_error_rate, 0.5)

    def test_words_heard_as_one_share_its_span(self) -> None:
        aligned = align(
            "I can not go.",
            said((" I", 0.0, 0.25), (" cannot", 0.25, 0.75), (" go.", 0.75, 1.0)),
            1.0,
        )
        self.assertEqual(aligned.words[1:3], (Word("can", 0.25, 0.5), Word("not", 0.5, 0.75)))
        self.assertEqual(aligned.word_error_rate, 0.5)

    def test_unheard_words_fill_the_gap_around_them(self) -> None:
        for name, heard, expected in (
            (
                "middle",
                said((" one", 0.125, 0.25), (" three", 0.75, 1.0)),
                (Word("one", 0.125, 0.25), Word("two", 0.25, 0.75), Word("three", 0.75, 1.0)),
            ),
            (
                "start",
                said((" two", 0.5, 0.75), (" three", 0.75, 1.0)),
                (Word("one", 0.0, 0.5), Word("two", 0.5, 0.75), Word("three", 0.75, 1.0)),
            ),
            (
                "end",
                said((" one", 0.125, 0.25), (" two", 0.25, 0.5)),
                (Word("one", 0.125, 0.25), Word("two", 0.25, 0.5), Word("three", 0.5, 1.5)),
            ),
            (
                "overlapping times",
                said((" one", 0.125, 0.75), (" three", 0.5, 1.0)),
                (Word("one", 0.125, 0.75), Word("two", 0.75, 0.75), Word("three", 0.5, 1.0)),
            ),
        ):
            with self.subTest(name):
                aligned = align("one two three", heard, 1.5)
                self.assertEqual(aligned.words, expected)
                self.assertAlmostEqual(aligned.word_error_rate, 1 / 3)

    def test_extra_heard_words_count_as_errors_but_time_nothing(self) -> None:
        aligned = align(
            "Hello there.",
            said((" Hello", 0.0, 0.3), (" um", 0.3, 0.5), (" there.", 0.5, 0.9)),
            1.0,
        )
        self.assertEqual(aligned, Aligned((Word("Hello", 0.0, 0.3), Word("there.", 0.5, 0.9)), 0.5))

    def test_punctuation_heard_as_a_word_is_ignored(self) -> None:
        aligned = align(
            "Hello there.",
            said((" Hello", 0.0, 0.3), (" ...", 0.3, 0.4), (" there.", 0.5, 0.9)),
            1.0,
        )
        self.assertEqual(aligned.word_error_rate, 0.0)

    def test_every_differing_stretch_adds_its_errors(self) -> None:
        heard = said(
            (" one", 0.0, 0.25), (" too", 0.25, 0.5), (" three", 0.5, 0.75), (" for", 0.75, 1.0)
        )
        self.assertEqual(align("one two three four", heard, 1.0).word_error_rate, 0.5)

    def test_a_long_line_of_repeated_words_still_aligns_word_by_word(self) -> None:
        repeated = ["the", "cat"] * 120
        heard = [
            Heard(word=f" {word}", start=index / 4, end=(index + 1) / 4)
            for index, word in enumerate(repeated)
        ]
        aligned = align(" ".join(["Dog", *repeated]), heard, 60.0)
        self.assertEqual(aligned.word_error_rate, 1 / 241)
        self.assertEqual(aligned.words[1:3], (Word("the", 0.0, 0.25), Word("cat", 0.25, 0.5)))

    def test_a_take_with_nothing_heard_spreads_the_line_over_the_take(self) -> None:
        self.assertEqual(
            align("one two", [], 1.0),
            Aligned((Word("one", 0.0, 0.5), Word("two", 0.5, 1.0)), 1.0),
        )

    def test_heard_times_outside_the_take_are_clamped(self) -> None:
        self.assertEqual(
            align("one", said((" one", -0.2, 1.4)), 1.0).words, (Word("one", 0.0, 1.0),)
        )

    @given(TEXT, recognitions(), st.floats(min_value=0.1, max_value=10))
    def test_every_script_word_is_timed_inside_the_take_in_its_spelling(
        self, text: str, heard: list[Heard], duration: float
    ) -> None:
        aligned = align(text, heard, duration)
        self.assertEqual([word.text for word in aligned.words], script_words(text))
        for word in aligned.words:
            self.assertLessEqual(0.0, word.start)
            self.assertLessEqual(word.start, word.end)
            self.assertLessEqual(word.end, duration)
        self.assertGreaterEqual(aligned.word_error_rate, 0.0)
