import unittest
from typing import Any

from pydantic import BaseModel, ValidationError

from animonio.spec.generation import Box, Brief, Candidate, Draft, Frame, Regions
from animonio.spec.models import Voice


def brief(**fields: Any) -> dict[str, Any]:
    document: dict[str, Any] = {
        "name": "Max",
        "voice": {"engine": "speech", "model": "kokoro", "voice": "am_michael"},
        "description": "A cheerful fox in a green hoodie",
        "style": "flat cartoon with thick outlines",
        "canvas": {"width": 256, "height": 384},
        "candidates": 2,
    }
    document.update(fields)
    return document


def draft(**fields: Any) -> dict[str, Any]:
    document: dict[str, Any] = {
        "candidates": [
            {"seed": 7, "workflow": "text-to-image", "prompt": "A fox."},
            {"seed": 8, "workflow": "text-to-image", "prompt": "A fox."},
        ]
    }
    document.update(fields)
    return document


def errors(model: type[BaseModel], document: object) -> list[tuple[object, ...]]:
    try:
        model.model_validate(document)
    except ValidationError as error:
        return [(*details["loc"], details["type"]) for details in error.errors()]
    return []


class BriefTest(unittest.TestCase):
    def test_a_brief_without_references_mouths_or_poses_is_valid(self) -> None:
        parsed = Brief.model_validate(brief())
        self.assertEqual(parsed.voice, Voice(engine="speech", model="kokoro", voice="am_michael"))
        self.assertEqual(parsed.canvas, Frame(width=256, height=384))
        self.assertEqual((parsed.references, parsed.mouths, parsed.poses), ([], [], {}))

    def test_every_field_but_references_mouths_and_poses_is_required(self) -> None:
        self.assertEqual(
            errors(Brief, {}),
            [
                (field, "missing")
                for field in ("name", "voice", "description", "style", "canvas", "candidates")
            ],
        )

    def test_texts_are_not_blank(self) -> None:
        self.assertEqual(
            errors(Brief, brief(name=" ", description="", style="\t")),
            [(field, "string_pattern_mismatch") for field in ("name", "description", "style")],
        )

    def test_the_canvas_is_a_multiple_of_16_from_256_to_2048(self) -> None:
        self.assertEqual(errors(Brief, brief(canvas={"width": 2048, "height": 256})), [])
        self.assertEqual(
            errors(Brief, brief(canvas={"width": 240, "height": 2064})),
            [("canvas", "width", "greater_than_equal"), ("canvas", "height", "less_than_equal")],
        )
        self.assertEqual(
            errors(Brief, brief(canvas={"width": 264, "height": 392})),
            [("canvas", "width", "multiple_of"), ("canvas", "height", "multiple_of")],
        )
        self.assertEqual(
            errors(Brief, brief(canvas={})),
            [("canvas", "width", "missing"), ("canvas", "height", "missing")],
        )

    def test_one_to_sixteen_candidates_are_drawn(self) -> None:
        self.assertEqual(errors(Brief, brief(candidates=1)), [])
        self.assertEqual(errors(Brief, brief(candidates=16)), [])
        self.assertEqual(errors(Brief, brief(candidates=0)), [("candidates", "greater_than_equal")])
        self.assertEqual(errors(Brief, brief(candidates=17)), [("candidates", "less_than_equal")])

    def test_up_to_three_references_by_their_path_in_the_character_directory(self) -> None:
        three = ["references/sketch.png", "references/photo.jpg", "art.webp"]
        self.assertEqual(Brief.model_validate(brief(references=three)).references, three)
        self.assertEqual(
            errors(Brief, brief(references=[*three, "more.png"])),
            [("references", "too_long")],
        )
        for path in ("../secret.png", "/etc/passwd", "Sketch.png", "sketch"):
            with self.subTest(path=path):
                self.assertEqual(
                    errors(Brief, brief(references=[path])),
                    [("references", 0, "string_pattern_mismatch")],
                )

    def test_extended_mouths_are_g_h_and_x(self) -> None:
        self.assertEqual(
            Brief.model_validate(brief(mouths=["x", "g", "h"])).mouths, ["x", "g", "h"]
        )
        self.assertEqual(errors(Brief, brief(mouths=["a"])), [("mouths", 0, "literal_error")])

    def test_poses_map_a_name_to_what_the_character_does(self) -> None:
        poses = {"wave": "raises the right paw and waves", "point-left": "points left"}
        self.assertEqual(Brief.model_validate(brief(poses=poses)).poses, poses)
        self.assertEqual(
            errors(Brief, brief(poses={"Wave": "waves", "sit": ""})),
            [
                ("poses", "Wave", "[key]", "string_pattern_mismatch"),
                ("poses", "sit", "string_pattern_mismatch"),
            ],
        )

    def test_unknown_fields_are_rejected(self) -> None:
        self.assertEqual(errors(Brief, brief(seed=7)), [("seed", "extra_forbidden")])


class DraftTest(unittest.TestCase):
    def test_a_new_draft_has_candidates_but_no_base_or_regions(self) -> None:
        parsed = Draft.model_validate(draft())
        self.assertEqual(
            parsed.candidates[1], Candidate(seed=8, workflow="text-to-image", prompt="A fox.")
        )
        self.assertEqual((parsed.base, parsed.regions), (None, None))

    def test_a_draft_needs_a_candidate_and_counts_its_base_from_one(self) -> None:
        self.assertEqual(errors(Draft, {}), [("candidates", "missing")])
        self.assertEqual(
            errors(Draft, draft(candidates=[], base=0)),
            [("candidates", "too_short"), ("base", "greater_than_equal")],
        )

    def test_a_candidate_records_its_seed_workflow_and_prompt(self) -> None:
        self.assertEqual(
            errors(Draft, draft(candidates=[{"seed": -1, "workflow": "Text", "prompt": " "}])),
            [
                ("candidates", 0, "seed", "greater_than_equal"),
                ("candidates", 0, "workflow", "string_pattern_mismatch"),
                ("candidates", 0, "prompt", "string_pattern_mismatch"),
            ],
        )

    def test_regions_are_pixel_boxes_for_the_eyes_and_the_mouth(self) -> None:
        box = {"left": 0, "top": 8, "right": 64, "bottom": 72}
        parsed = Draft.model_validate(draft(base=2, regions={"eyes": box, "mouth": box}))
        self.assertEqual(
            parsed.regions,
            Regions(eyes=Box(left=0, top=8, right=64, bottom=72), mouth=Box(**box)),
        )
        negative = {"left": -1, "top": -1, "right": -1, "bottom": -1}
        self.assertEqual(
            errors(Draft, draft(regions={"eyes": negative, "mouth": {}})),
            [
                *(("regions", "eyes", edge, "greater_than_equal") for edge in negative),
                *(("regions", "mouth", edge, "missing") for edge in negative),
            ],
        )
