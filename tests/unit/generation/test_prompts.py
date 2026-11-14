import unittest

from animonio.generation import prompts
from animonio.spec.generation import Brief
from tests.unit.spec.test_generation import brief

FRAMING = (
    "A full-body character seen from the front, standing upright with the arms relaxed at the "
    "sides, eyes open, mouth closed, and a neutral expression, centred on a plain white "
    "background, with no text and no shadow."
)


class CandidateTest(unittest.TestCase):
    def test_the_prompt_joins_description_style_and_framing_as_sentences(self) -> None:
        self.assertEqual(
            prompts.candidate(Brief.model_validate(brief())),
            "A cheerful fox in a green hoodie. Style: flat cartoon with thick outlines. " + FRAMING,
        )

    def test_text_that_already_ends_a_sentence_keeps_its_ending(self) -> None:
        for ending in (".", "!", "?"):
            with self.subTest(ending=ending):
                drawn = Brief.model_validate(
                    brief(description=f" A fox{ending} ", style=f" pastel{ending}\n")
                )
                self.assertEqual(
                    prompts.candidate(drawn), f"A fox{ending} Style: pastel{ending} {FRAMING}"
                )

    def test_references_ask_to_keep_the_look_of_the_reference_images(self) -> None:
        drawn = Brief.model_validate(brief(references=["sketch.png"]))
        self.assertTrue(
            prompts.candidate(drawn).endswith(
                f"{FRAMING} Keep the character's look from the reference images."
            )
        )


class EditTest(unittest.TestCase):
    def test_closed_eyes_keep_everything_else(self) -> None:
        self.assertEqual(
            prompts.EYES,
            "Close the character's eyes fully, as in a blink. Keep everything else exactly the "
            "same: the mouth, the pose, the colours, the outlines, the framing, and the plain "
            "white background.",
        )

    def test_a_mouth_shape_changes_only_the_mouth_as_rhubarb_defines_it(self) -> None:
        self.assertEqual(
            prompts.mouth("d"),
            "Change only the mouth: make it wide open, as for the vowel in father. Keep "
            "everything else exactly the same: the eyes, the pose, the colours, the outlines, "
            "the framing, and the plain white background.",
        )
        self.assertEqual(sorted(prompts.SHAPES), list("abcdefghx"))

    def test_a_pose_changes_only_the_body_and_keeps_the_face_in_place(self) -> None:
        self.assertEqual(
            prompts.pose(" raises the right paw and waves. "),
            "Change only the body pose so that the character raises the right paw and waves. "
            "Keep the head, the face, the eyes, and the mouth exactly where they are and "
            "unchanged, and keep the colours, the outlines, the framing, and the plain white "
            "background.",
        )
        self.assertTrue(
            prompts.pose("points at a big X.").startswith(
                "Change only the body pose so that the character points at a big X. Keep "
            )
        )
