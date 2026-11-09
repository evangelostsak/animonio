import itertools
import unittest

from hypothesis import given
from hypothesis import strategies as st

from animonio.spec.models import Captions
from animonio.stages.captions.align import Word
from animonio.stages.captions.cues import Cue, cues, joined, pieces, rows, srt, timestamp, vtt

LINE = "Hi, I am Max and I love invoices."
TIMES = (0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 1.75, 2.5)
TWO_CUES = [
    Cue(1000, 3500, ("Hi, I am Max", "and I love")),
    Cue(3500, 4000, ("invoices.",)),
]


def timed(text: str = LINE, times: tuple[float, ...] = TIMES) -> list[Word]:
    return [
        Word(word, start, start + 0.25) for word, start in zip(text.split(), times, strict=True)
    ]


def layout(width: int, height: int) -> Captions:
    return Captions(max_chars_per_line=width, max_lines_per_cue=height)


@st.composite
def lines(draw: st.DrawFn) -> list[Word]:
    texts = draw(
        st.lists(
            st.lists(
                st.text(alphabet="abcXYZ,.", min_size=1, max_size=30), min_size=1, max_size=2
            ).map(" ".join),
            min_size=1,
            max_size=12,
        )
    )
    starts = sorted(
        draw(
            st.lists(st.floats(min_value=0, max_value=6), min_size=len(texts), max_size=len(texts))
        )
    )
    return [Word(text, start, start) for text, start in zip(texts, starts, strict=True)]


class PiecesTest(unittest.TestCase):
    def test_a_word_wider_than_a_row_is_cut_into_row_wide_pieces(self) -> None:
        self.assertEqual(
            pieces(Word("internationalization", 0.1, 0.5), 10),
            [Word("internatio", 0.1, 0.5), Word("nalization", 0.1, 0.5)],
        )
        self.assertEqual(pieces(Word("Max.", 0.1, 0.5), 4), [Word("Max.", 0.1, 0.5)])


class RowsTest(unittest.TestCase):
    def test_words_fill_each_row_up_to_its_width(self) -> None:
        self.assertEqual(
            [joined(row) for row in rows(timed(), 12)],
            ["Hi, I am Max", "and I love", "invoices."],
        )
        self.assertEqual([joined(row) for row in rows(timed(), 33)], [LINE])


class CuesTest(unittest.TestCase):
    def test_rows_group_into_cues_that_last_until_the_next_cue_or_the_line_end(self) -> None:
        self.assertEqual(cues(timed(), 1000, 4000, layout(12, 2)), TWO_CUES)
        self.assertEqual(
            cues(timed(), 1000, 4000, layout(12, 1)),
            [
                Cue(1000, 2000, ("Hi, I am Max",)),
                Cue(2000, 3500, ("and I love",)),
                Cue(3500, 4000, ("invoices.",)),
            ],
        )

    def test_cues_never_leave_their_line_or_run_backwards(self) -> None:
        late = timed(times=(0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 1.75, 9.0))
        self.assertEqual(cues(late, 1000, 4000, layout(12, 2))[1], Cue(4000, 4000, ("invoices.",)))
        backwards = timed(times=(0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 0.25))
        self.assertEqual(
            [(cue.start, cue.end) for cue in cues(backwards, 1000, 4000, layout(12, 2))],
            [(1500, 1500), (1500, 4000)],
        )

    @given(
        lines(),
        st.integers(min_value=10, max_value=80),
        st.integers(min_value=1, max_value=3),
        st.integers(min_value=0, max_value=60_000),
        st.integers(min_value=0, max_value=60_000),
    )
    def test_cues_respect_the_layout_and_stay_inside_the_line(
        self, words: list[Word], width: int, height: int, start: int, length: int
    ) -> None:
        laid = cues(words, start, start + length, layout(width, height))
        self.assertEqual(laid[-1].end, start + length)
        for before, after in itertools.pairwise(laid):
            self.assertEqual(before.end, after.start)
        for cue in laid:
            self.assertLessEqual(start, cue.start)
            self.assertLessEqual(cue.start, cue.end)
            self.assertLessEqual(len(cue.rows), height)
            for row in cue.rows:
                self.assertLessEqual(len(row), width)
                self.assertTrue(row)
        shown = "".join(row for cue in laid for row in cue.rows).replace(" ", "")
        self.assertEqual(shown, "".join(word.text for word in words).replace(" ", ""))


class TimestampTest(unittest.TestCase):
    def test_times_have_hours_minutes_seconds_and_milliseconds(self) -> None:
        self.assertEqual(timestamp(0, ","), "00:00:00,000")
        self.assertEqual(timestamp(3_723_004, ","), "01:02:03,004")
        self.assertEqual(timestamp(59_999, "."), "00:00:59.999")
        self.assertEqual(timestamp(360_000_000, "."), "100:00:00.000")


class SubtitleFileTest(unittest.TestCase):
    def test_srt_numbers_every_cue(self) -> None:
        self.assertEqual(
            srt(TWO_CUES),
            "1\n00:00:01,000 --> 00:00:03,500\nHi, I am Max\nand I love\n\n"
            "2\n00:00:03,500 --> 00:00:04,000\ninvoices.\n",
        )
        self.assertEqual(srt([]), "")

    def test_webvtt_starts_with_its_header_and_escapes_markup(self) -> None:
        self.assertEqual(
            vtt([*TWO_CUES, Cue(4000, 5000, ("Tom & <Jerry> -->",))]),
            "WEBVTT\n\n00:00:01.000 --> 00:00:03.500\nHi, I am Max\nand I love\n\n"
            "00:00:03.500 --> 00:00:04.000\ninvoices.\n\n"
            "00:00:04.000 --> 00:00:05.000\nTom &amp; &lt;Jerry&gt; --&gt;\n",
        )
        self.assertEqual(vtt([]), "WEBVTT\n")
