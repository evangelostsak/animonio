import re
import unittest

from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError
from pydantic_core import ErrorDetails

from animonio.spec.models import (
    CHARACTER_REF_PATTERN,
    ID_PATTERN,
    Act,
    Alignment,
    Ambience,
    Captions,
    CharacterElement,
    Clip,
    Footsteps,
    ImageElement,
    Loudness,
    Music,
    Place,
    Project,
    Shot,
    Sound,
    Speech,
    Spot,
    TextElement,
    Timeline,
    Turn,
    Verification,
    VideoElement,
)
from tests.unit.pipeline.documents import errors, minimal, with_line, with_scene

IDS = st.from_regex(ID_PATTERN, fullmatch=True)


def with_format(**fields: object) -> dict[str, object]:
    document = minimal()
    document["format"].update(fields)
    return document


def with_section(section: str, value: object) -> dict[str, object]:
    document = minimal()
    document[section] = value
    return document


def with_element(element: dict[str, object]) -> dict[str, object]:
    return with_scene(elements=[element])


class ProjectTest(unittest.TestCase):
    def test_minimal_project_fills_every_optional_section_with_its_default(self) -> None:
        project = Project.model_validate(minimal())
        self.assertEqual(project.loudness, Loudness(integrated_lufs=-16.0, true_peak_dbtp=-1.5))
        self.assertEqual(
            project.captions, Captions(burn_in=False, max_chars_per_line=42, max_lines_per_cue=2)
        )
        self.assertEqual(project.seed, 0)
        self.assertEqual((project.characters, project.assets, project.music), ({}, {}, None))

    def test_format_and_scenes_are_required(self) -> None:
        self.assertEqual(errors({}), [(("format",), "missing"), (("scenes",), "missing")])

    def test_a_project_needs_a_scene(self) -> None:
        self.assertEqual(errors(with_section("scenes", [])), [(("scenes",), "too_short")])

    def test_unknown_fields_are_rejected_at_every_level(self) -> None:
        document = with_line(hlod=1)
        document["title"] = "x"
        self.assertEqual(
            errors(document),
            [
                (("scenes", 0, "lines", 0, "hlod"), "extra_forbidden"),
                (("title",), "extra_forbidden"),
            ],
        )

    def test_seed_must_not_be_negative(self) -> None:
        self.assertEqual(errors(with_section("seed", 7)), [])
        self.assertEqual(errors(with_section("seed", -1)), [(("seed",), "greater_than_equal")])

    def test_values_keep_their_yaml_type(self) -> None:
        self.assertEqual(errors(with_format(fps="30")), [(("format", "fps"), "int_type")])
        self.assertEqual(errors(with_format(fps=True)), [(("format", "fps"), "int_type")])
        self.assertEqual(errors(with_section("seed", 1.0)), [(("seed",), "int_type")])

    def test_projects_are_immutable(self) -> None:
        project = Project.model_validate(minimal())
        with self.assertRaises(ValidationError):
            project.seed = 1


class FormatTest(unittest.TestCase):
    def test_width_and_height_are_even_pixel_counts_up_to_8192(self) -> None:
        for size in (2, 8192):
            with self.subTest(size=size):
                self.assertEqual(errors(with_format(width=size, height=size)), [])
        for size, kind in ((0, "greater_than"), (1921, "multiple_of"), (8194, "less_than_equal")):
            with self.subTest(size=size):
                self.assertEqual(
                    errors(with_format(width=size, height=size)),
                    [(("format", "width"), kind), (("format", "height"), kind)],
                )

    @given(st.integers(min_value=1, max_value=4096))
    def test_every_even_size_in_range_is_accepted(self, half: int) -> None:
        self.assertEqual(errors(with_format(width=half * 2, height=half * 2)), [])

    def test_fps_is_between_1_and_120(self) -> None:
        self.assertEqual(errors(with_format(fps=1)), [])
        self.assertEqual(errors(with_format(fps=120)), [])
        self.assertEqual(errors(with_format(fps=0)), [(("format", "fps"), "greater_than_equal")])
        self.assertEqual(errors(with_format(fps=121)), [(("format", "fps"), "less_than_equal")])


class LoudnessTest(unittest.TestCase):
    def test_integrated_loudness_is_at_least_minus_70_and_below_0(self) -> None:
        self.assertEqual(errors(with_section("loudness", {"integrated_lufs": -70})), [])
        self.assertEqual(errors(with_section("loudness", {"integrated_lufs": -0.1})), [])
        self.assertEqual(
            errors(with_section("loudness", {"integrated_lufs": -70.1})),
            [(("loudness", "integrated_lufs"), "greater_than_equal")],
        )
        self.assertEqual(
            errors(with_section("loudness", {"integrated_lufs": 0})),
            [(("loudness", "integrated_lufs"), "less_than")],
        )

    def test_true_peak_is_between_minus_20_and_0(self) -> None:
        self.assertEqual(errors(with_section("loudness", {"true_peak_dbtp": -20})), [])
        self.assertEqual(errors(with_section("loudness", {"true_peak_dbtp": 0})), [])
        self.assertEqual(
            errors(with_section("loudness", {"true_peak_dbtp": -20.5})),
            [(("loudness", "true_peak_dbtp"), "greater_than_equal")],
        )
        self.assertEqual(
            errors(with_section("loudness", {"true_peak_dbtp": 0.5})),
            [(("loudness", "true_peak_dbtp"), "less_than_equal")],
        )

    def test_one_target_keeps_the_other_default(self) -> None:
        project = Project.model_validate(with_section("loudness", {"integrated_lufs": -14}))
        self.assertEqual(project.loudness, Loudness(integrated_lufs=-14.0, true_peak_dbtp=-1.5))


class SpeechTest(unittest.TestCase):
    def test_takes_are_trimmed_below_minus_50_dbfs_with_half_second_pauses_by_default(self) -> None:
        self.assertEqual(
            Project.model_validate(minimal()).speech, Speech(silence_dbfs=-50.0, max_pause=0.5)
        )

    def test_the_silence_level_is_at_least_minus_96_and_below_0_dbfs(self) -> None:
        self.assertEqual(errors(with_section("speech", {"silence_dbfs": -96})), [])
        self.assertEqual(errors(with_section("speech", {"silence_dbfs": -0.5})), [])
        self.assertEqual(
            errors(with_section("speech", {"silence_dbfs": -96.5})),
            [(("speech", "silence_dbfs"), "greater_than_equal")],
        )
        self.assertEqual(
            errors(with_section("speech", {"silence_dbfs": 0})),
            [(("speech", "silence_dbfs"), "less_than")],
        )

    def test_the_pause_cap_is_above_0_and_at_most_10_seconds(self) -> None:
        self.assertEqual(errors(with_section("speech", {"max_pause": 10})), [])
        self.assertEqual(errors(with_section("speech", {"max_pause": 0.01})), [])
        self.assertEqual(
            errors(with_section("speech", {"max_pause": 0})),
            [(("speech", "max_pause"), "greater_than")],
        )
        self.assertEqual(
            errors(with_section("speech", {"max_pause": 10.5})),
            [(("speech", "max_pause"), "less_than_equal")],
        )


class TimelineTest(unittest.TestCase):
    def test_lines_are_035_and_scenes_08_seconds_apart_by_default(self) -> None:
        self.assertEqual(
            Project.model_validate(minimal()).timeline, Timeline(line_gap=0.35, scene_gap=0.8)
        )

    def test_gaps_are_between_0_and_10_seconds(self) -> None:
        self.assertEqual(errors(with_section("timeline", {"line_gap": 0, "scene_gap": 10})), [])
        self.assertEqual(
            errors(with_section("timeline", {"line_gap": -0.5, "scene_gap": 10.5})),
            [
                (("timeline", "line_gap"), "greater_than_equal"),
                (("timeline", "scene_gap"), "less_than_equal"),
            ],
        )

    def test_the_scene_gap_is_larger_than_the_line_gap(self) -> None:
        for gaps in ({"line_gap": 0.8}, {"line_gap": 1, "scene_gap": 0.5}):
            with self.subTest(gaps=gaps):
                self.assertEqual(
                    errors(with_section("timeline", gaps)), [(("timeline",), "scene_gap")]
                )
        self.assertEqual(errors(with_section("timeline", {"line_gap": 0.79})), [])


class AlignmentTest(unittest.TestCase):
    def test_the_language_is_detected_and_bad_takes_start_above_30_percent_by_default(
        self,
    ) -> None:
        self.assertEqual(
            Project.model_validate(minimal()).alignment,
            Alignment(language=None, max_word_error_rate=0.3),
        )

    def test_the_language_is_a_two_letter_code(self) -> None:
        self.assertEqual(errors(with_section("alignment", {"language": "de"})), [])
        for language in ("eng", "EN", "e", "e1"):
            with self.subTest(language=language):
                self.assertEqual(
                    errors(with_section("alignment", {"language": language})),
                    [(("alignment", "language"), "string_pattern_mismatch")],
                )

    def test_the_word_error_rate_limit_is_between_0_and_1(self) -> None:
        for rate in (0, 1):
            with self.subTest(rate=rate):
                self.assertEqual(
                    errors(with_section("alignment", {"max_word_error_rate": rate})), []
                )
        for outside, kind in ((-0.1, "greater_than_equal"), (1.1, "less_than_equal")):
            with self.subTest(rate=outside):
                self.assertEqual(
                    errors(with_section("alignment", {"max_word_error_rate": outside})),
                    [(("alignment", "max_word_error_rate"), kind)],
                )


class IdTest(unittest.TestCase):
    @given(IDS)
    def test_lowercase_words_joined_by_hyphens_are_ids(self, name: str) -> None:
        self.assertEqual(errors(with_scene(id=name)), [])

    def test_other_names_are_not_ids(self) -> None:
        for name in ("Intro", "intro scene", "intro_scene", "-intro", "intro-", "intro--2", ""):
            with self.subTest(name=name):
                self.assertEqual(
                    errors(with_scene(id=name)),
                    [(("scenes", 0, "id"), "string_pattern_mismatch")],
                )

    def test_mapping_keys_are_ids(self) -> None:
        document = minimal()
        document["voices"]["Narrator"] = document["voices"]["narrator"]
        self.assertEqual(
            errors(document), [(("voices", "Narrator", "[key]"), "string_pattern_mismatch")]
        )


class VoiceTest(unittest.TestCase):
    def test_model_and_voice_are_single_words(self) -> None:
        document = minimal()
        document["voices"]["narrator"].update(model="Kokoro 82M", voice="af heart")
        self.assertEqual(
            errors(document),
            [
                (("voices", "narrator", "model"), "string_pattern_mismatch"),
                (("voices", "narrator", "voice"), "string_pattern_mismatch"),
            ],
        )

    def test_settings_default_to_none_and_pass_scalars_through(self) -> None:
        self.assertEqual(Project.model_validate(minimal()).voices["narrator"].settings, {})
        settings = {"speed": 1.1, "steps": 4, "emotion": "calm", "stream": False}
        document = minimal()
        document["voices"]["narrator"]["settings"] = settings
        self.assertEqual(Project.model_validate(document).voices["narrator"].settings, settings)

    def test_settings_hold_only_scalars(self) -> None:
        document = minimal()
        document["voices"]["narrator"]["settings"] = {"tags": ["calm"]}
        self.assertEqual(
            {loc for loc, _ in errors(document)},
            {
                ("voices", "narrator", "settings", "tags", "str"),
                ("voices", "narrator", "settings", "tags", "int"),
                ("voices", "narrator", "settings", "tags", "float"),
                ("voices", "narrator", "settings", "tags", "bool"),
            },
        )


class CharacterTest(unittest.TestCase):
    def with_ref(self, ref: str) -> dict[str, object]:
        return with_section("characters", {"max": {"ref": ref, "voice": "narrator"}})

    @given(IDS, st.integers(min_value=1))
    def test_frozen_versions_are_references(self, name: str, version: int) -> None:
        self.assertEqual(errors(self.with_ref(f"{name}@v{version}")), [])

    def test_anything_else_is_not_a_reference(self) -> None:
        for ref in ("max", "max@v0", "max@v01", "max@2", "Max@v1", "characters/max@v2"):
            with self.subTest(ref=ref):
                self.assertEqual(
                    errors(self.with_ref(ref)),
                    [(("characters", "max", "ref"), "string_pattern_mismatch")],
                )

    def test_a_character_wears_its_first_outfit_unless_the_project_names_one(self) -> None:
        character = {"ref": "max@v1", "voice": "narrator"}
        for fields, outfit in (({}, None), ({"outfit": "winter-coat"}, "winter-coat")):
            with self.subTest(outfit=outfit):
                document = with_section("characters", {"max": character | fields})
                self.assertEqual(Project.model_validate(document).characters["max"].outfit, outfit)
        document = with_section("characters", {"max": character | {"outfit": "Winter Coat"}})
        self.assertEqual(
            errors(document),
            [(("characters", "max", "outfit"), "string_pattern_mismatch")],
        )

    def test_a_character_wears_what_the_project_and_then_the_scene_names(self) -> None:
        character = {"ref": "max@v1", "voice": "narrator"}
        element: dict[str, object] = {"type": "character", "character": "max"}
        document = with_element(element) | {"characters": {"max": character}}
        project = Project.model_validate(document)
        self.assertIsNone(project.characters["max"].accessories)
        shown = project.scenes[0].elements[0].model_dump()
        self.assertEqual(
            [shown[name] for name in ("outfit", "accessories", "holds")], [None, None, {}]
        )
        clothes = {"outfit": "winter", "accessories": ["hat"]}
        held = {"holds": {"left": "flag", "right": "cup"}}
        document = with_element(element | clothes | held)
        self.assertEqual(errors(document | {"characters": {"max": character | clothes}}), [])

    def test_a_character_holds_things_in_its_left_and_its_right_hand(self) -> None:
        element: dict[str, object] = {"type": "character", "character": "max"}
        document = with_element(element | {"holds": {"mouth": "stick"}})
        self.assertEqual([kind for _, kind in errors(document)], ["literal_error"])

    def test_reference_pattern_names_id_and_version(self) -> None:
        self.assertIsNotNone(re.fullmatch(CHARACTER_REF_PATTERN, "office-cat@v12"))


class MusicTest(unittest.TestCase):
    def with_music(self, **fields: object) -> dict[str, object]:
        return with_section("music", {"asset": "bed", **fields})

    def test_gain_defaults_to_a_quarter_and_bpm_to_no_snapping(self) -> None:
        self.assertEqual(
            Project.model_validate(self.with_music()).music,
            Music(asset="bed", gain=0.25, bpm=None),
        )

    def test_gain_is_above_0_and_at_most_1(self) -> None:
        self.assertEqual(errors(self.with_music(gain=1)), [])
        self.assertEqual(errors(self.with_music(gain=0)), [(("music", "gain"), "greater_than")])
        self.assertEqual(
            errors(self.with_music(gain=1.01)), [(("music", "gain"), "less_than_equal")]
        )

    def test_bpm_is_above_0_and_at_most_300(self) -> None:
        self.assertEqual(errors(self.with_music(bpm=300)), [])
        self.assertEqual(errors(self.with_music(bpm=92.5)), [])
        self.assertEqual(errors(self.with_music(bpm=0)), [(("music", "bpm"), "greater_than")])
        self.assertEqual(errors(self.with_music(bpm=301)), [(("music", "bpm"), "less_than_equal")])


class CaptionsTest(unittest.TestCase):
    def test_line_length_is_10_to_80_characters(self) -> None:
        for chars in (10, 80):
            with self.subTest(chars=chars):
                self.assertEqual(
                    errors(with_section("captions", {"max_chars_per_line": chars})), []
                )
        for chars, kind in ((9, "greater_than_equal"), (81, "less_than_equal")):
            with self.subTest(chars=chars):
                self.assertEqual(
                    errors(with_section("captions", {"max_chars_per_line": chars})),
                    [(("captions", "max_chars_per_line"), kind)],
                )

    def test_a_cue_holds_1_to_3_lines(self) -> None:
        for lines in (1, 3):
            with self.subTest(lines=lines):
                self.assertEqual(errors(with_section("captions", {"max_lines_per_cue": lines})), [])
        for lines, kind in ((0, "greater_than_equal"), (4, "less_than_equal")):
            with self.subTest(lines=lines):
                self.assertEqual(
                    errors(with_section("captions", {"max_lines_per_cue": lines})),
                    [(("captions", "max_lines_per_cue"), kind)],
                )

    def test_burn_in_is_a_boolean(self) -> None:
        project = Project.model_validate(with_section("captions", {"burn_in": True}))
        self.assertEqual(
            project.captions,
            Captions(
                burn_in=True, max_chars_per_line=42, max_lines_per_cue=2, enter=None, exit=None
            ),
        )
        self.assertEqual(
            errors(with_section("captions", {"burn_in": "yes"})),
            [(("captions", "burn_in"), "bool_type")],
        )

    def test_burned_in_captions_name_their_animations_by_id(self) -> None:
        captions = {"enter": "fade-in", "exit": "fade-out"}
        project = Project.model_validate(with_section("captions", captions))
        self.assertEqual((project.captions.enter, project.captions.exit), ("fade-in", "fade-out"))
        self.assertEqual(
            errors(with_section("captions", {"enter": "Fade In"})),
            [(("captions", "enter"), "string_pattern_mismatch")],
        )


class VerificationTest(unittest.TestCase):
    def test_one_lu_half_a_db_and_speech_gaps_of_12_and_25_seconds_by_default(self) -> None:
        self.assertEqual(
            Project.model_validate(minimal()).verification,
            Verification(
                integrated_tolerance=1.0,
                true_peak_tolerance=0.5,
                warn_silence=1.2,
                fail_silence=2.5,
            ),
        )

    def test_tolerances_are_between_0_and_10(self) -> None:
        tolerances = {"integrated_tolerance": 0, "true_peak_tolerance": 10}
        self.assertEqual(errors(with_section("verification", tolerances)), [])
        self.assertEqual(
            errors(
                with_section(
                    "verification", {"integrated_tolerance": -0.1, "true_peak_tolerance": 10.5}
                )
            ),
            [
                (("verification", "integrated_tolerance"), "greater_than_equal"),
                (("verification", "true_peak_tolerance"), "less_than_equal"),
            ],
        )

    def test_silences_are_above_0_and_at_most_60_seconds(self) -> None:
        silences = {"warn_silence": 0.01, "fail_silence": 60}
        self.assertEqual(errors(with_section("verification", silences)), [])
        self.assertEqual(
            errors(with_section("verification", {"warn_silence": 0, "fail_silence": 60.5})),
            [
                (("verification", "warn_silence"), "greater_than"),
                (("verification", "fail_silence"), "less_than_equal"),
            ],
        )

    def test_the_failing_silence_is_longer_than_the_warning_one(self) -> None:
        for silences in ({"warn_silence": 2.5}, {"warn_silence": 3, "fail_silence": 2}):
            with self.subTest(silences=silences):
                self.assertEqual(
                    errors(with_section("verification", silences)),
                    [(("verification",), "fail_silence")],
                )
        self.assertEqual(errors(with_section("verification", {"warn_silence": 2.49})), [])


class ElementTest(unittest.TestCase):
    def test_type_selects_the_element_kind(self) -> None:
        elements = [
            {"type": "character", "character": "max"},
            {"type": "image", "asset": "logo"},
            {"type": "video", "asset": "forest"},
            {"type": "text", "text": "Hello"},
        ]
        scene = Project.model_validate(with_scene(elements=elements)).scenes[0]
        self.assertEqual(
            [type(element) for element in scene.elements],
            [CharacterElement, ImageElement, VideoElement, TextElement],
        )

    def test_a_clip_holds_its_last_frame_unless_it_loops(self) -> None:
        elements = [
            {"type": "video", "asset": "forest"},
            {"type": "video", "asset": "forest", "after_end": "loop"},
        ]
        scene = Project.model_validate(
            with_scene(elements=elements, background_video={"asset": "forest"})
        ).scenes[0]
        self.assertEqual(scene.background_video, Clip(asset="forest", after_end="hold"))
        self.assertEqual(
            scene.elements,
            [
                VideoElement(type="video", asset="forest", after_end="hold"),
                VideoElement(type="video", asset="forest", after_end="loop"),
            ],
        )
        self.assertEqual(
            errors(with_element({"type": "video", "asset": "forest", "after_end": "stop"})),
            [(("scenes", 0, "elements", 0, "video", "after_end"), "literal_error")],
        )

    def test_placement_and_timing_default_to_the_centre_and_the_whole_scene(self) -> None:
        element = (
            Project.model_validate(with_element({"type": "character", "character": "max"}))
            .scenes[0]
            .elements[0]
        )
        self.assertEqual(
            element,
            CharacterElement(
                type="character",
                character="max",
                pose=None,
                poses={},
                x=0.5,
                y=0.5,
                enter=None,
                exit=None,
                from_line=None,
                until_line=None,
                id=None,
                depth=0,
                acts=[],
            ),
        )

    def test_a_character_switches_poses_by_line_id_or_back_to_its_default(self) -> None:
        poses = {"l01": "wave", "l02": None}
        element = (
            Project.model_validate(
                with_element({"type": "character", "character": "max", "poses": poses})
            )
            .scenes[0]
            .elements[0]
        )
        self.assertEqual(element, CharacterElement(type="character", character="max", poses=poses))
        self.assertEqual(
            errors(
                with_element({"type": "character", "character": "max", "poses": {"L1": "Wave"}})
            ),
            [
                (
                    ("scenes", 0, "elements", 0, "character", "poses", "L1", "[key]"),
                    "string_pattern_mismatch",
                ),
                (
                    ("scenes", 0, "elements", 0, "character", "poses", "L1"),
                    "string_pattern_mismatch",
                ),
            ],
        )

    def test_a_character_faces_the_viewer_until_it_turns_by_line_id(self) -> None:
        turns = {"l01": {"head_yaw": 20}, "l02": {}}
        element = (
            Project.model_validate(
                with_element({"type": "character", "character": "max", "turns": turns})
            )
            .scenes[0]
            .elements[0]
        )
        self.assertEqual(
            element,
            CharacterElement(
                type="character",
                character="max",
                turn=Turn(head_yaw=0, head_pitch=0, head_roll=0, body_yaw=0, body_pitch=0),
                turns={"l01": Turn(head_yaw=20.0), "l02": Turn(body_roll=0)},
            ),
        )

    def test_the_head_turns_up_to_30_degrees_and_the_body_up_to_10(self) -> None:
        limits = {"head_yaw": 30, "head_pitch": -30, "head_roll": 30.0}
        limits |= {"body_yaw": -10, "body_pitch": 10.0, "body_roll": -10}
        self.assertEqual(Turn.model_validate(limits), Turn(**limits))
        beyond = {"head_yaw": 30.5, "head_pitch": -31, "head_roll": 45}
        beyond |= {"body_yaw": -10.5, "body_pitch": 11, "body_roll": 20}
        self.assertEqual(
            [(error["loc"], error["type"]) for error in self.validation_errors(Turn, beyond)],
            [
                (("head_yaw",), "less_than_equal"),
                (("head_pitch",), "greater_than_equal"),
                (("head_roll",), "less_than_equal"),
                (("body_yaw",), "greater_than_equal"),
                (("body_pitch",), "less_than_equal"),
                (("body_roll",), "less_than_equal"),
            ],
        )
        self.assertEqual(
            errors(with_element({"type": "character", "character": "max", "turns": {"L1": {}}})),
            [
                (
                    ("scenes", 0, "elements", 0, "character", "turns", "L1", "[key]"),
                    "string_pattern_mismatch",
                )
            ],
        )

    def validation_errors(self, model: type[Turn], document: object) -> list[ErrorDetails]:
        with self.assertRaises(ValidationError) as caught:
            model.model_validate(document)
        return caught.exception.errors()

    def test_position_is_a_fraction_of_the_frame(self) -> None:
        self.assertEqual(errors(with_element({"type": "text", "text": "a", "x": 0, "y": 1})), [])
        self.assertEqual(
            errors(with_element({"type": "text", "text": "a", "x": -0.1, "y": 1.1})),
            [
                (("scenes", 0, "elements", 0, "text", "x"), "greater_than_equal"),
                (("scenes", 0, "elements", 0, "text", "y"), "less_than_equal"),
            ],
        )

    def test_a_character_may_stand_beside_the_frame_and_behind_the_front_line(self) -> None:
        character: dict[str, object] = {"type": "character", "character": "max"}
        nearest: dict[str, object] = {"x": -1, "depth": -1.5}
        farthest: dict[str, object] = {"x": 2, "depth": 20}
        for fields in (nearest, farthest):
            with self.subTest(fields=fields):
                self.assertEqual(errors(with_element(character | fields)), [])
        place = ("scenes", 0, "elements", 0, "character")
        self.assertEqual(
            errors(with_element(character | {"x": -1.1, "depth": -1.6})),
            [((*place, "x"), "greater_than_equal"), ((*place, "depth"), "greater_than_equal")],
        )
        self.assertEqual(
            errors(with_element(character | {"x": 2.1, "depth": 20.1})),
            [((*place, "x"), "less_than_equal"), ((*place, "depth"), "less_than_equal")],
        )

    def test_a_character_stands_across_the_video_in_metres_or_in_a_place(self) -> None:
        character: dict[str, object] = {"type": "character", "character": "max"}
        path = ("scenes", 0, "elements", 0, "character")
        good: list[dict[str, object]] = [
            {"across": 40, "depth": 2},
            {"across": -40},
            {"across": 0, "x": 0.5},
            {"place": "gate"},
            {"place": "gate", "x": 0.5, "depth": 0},
        ]
        for fields in good:
            with self.subTest(fields=fields):
                self.assertEqual(errors(with_element(character | fields)), [])
        self.assertEqual(
            errors(with_element(character | {"across": -40.1})),
            [((*path, "across"), "greater_than_equal")],
        )
        wrong: list[dict[str, object]] = [{"x": 0.4}, {"across": 0}, {"depth": 1}]
        for fields in wrong:
            with self.subTest(fields=fields):
                self.assertEqual(
                    errors(with_element(character | {"place": "gate"} | fields)),
                    [(path, "one_place")],
                )
        both = with_element(character | {"across": 1, "x": 0.4})
        self.assertEqual(errors(both), [(path, "x_or_across")])
        reported: list[tuple[dict[str, object], str]] = [
            ({"across": 1, "x": 0.4}, "needs x or across, not both"),
            ({"place": "gate", "depth": 1}, "needs place, or x or across and depth"),
        ]
        for fields, message in reported:
            with self.subTest(message=message), self.assertRaisesRegex(ValidationError, message):
                CharacterElement.model_validate(character | fields)
        with self.assertRaisesRegex(ValidationError, "needs exactly one of x or across"):
            Place()

    def test_every_element_may_have_a_name(self) -> None:
        elements: list[dict[str, object]] = [
            {"type": "character", "character": "max"},
            {"type": "image", "asset": "logo"},
            {"type": "video", "asset": "forest"},
            {"type": "text", "text": "Hello"},
        ]
        for element in elements:
            with self.subTest(element=element):
                self.assertEqual(errors(with_element(element | {"id": "sign-2"})), [])
                self.assertEqual(
                    errors(with_element(element | {"id": "Sign"})),
                    [
                        (
                            ("scenes", 0, "elements", 0, element["type"], "id"),
                            "string_pattern_mismatch",
                        )
                    ],
                )

    def test_unknown_or_missing_type_is_rejected(self) -> None:
        self.assertEqual(
            errors(with_element({"type": "sound"})),
            [(("scenes", 0, "elements", 0), "union_tag_invalid")],
        )
        self.assertEqual(
            errors(with_element({"text": "a"})),
            [(("scenes", 0, "elements", 0), "union_tag_not_found")],
        )

    def test_text_must_not_be_blank(self) -> None:
        self.assertEqual(
            errors(with_element({"type": "text", "text": " \t"})),
            [(("scenes", 0, "elements", 0, "text", "text"), "string_pattern_mismatch")],
        )


class ActTest(unittest.TestCase):
    def errors(self, document: object) -> list[tuple[object, ...]]:
        try:
            Act.model_validate(document)
        except ValidationError as error:
            return [(*details["loc"], details["type"]) for details in error.errors()]
        return []

    def test_an_act_starts_with_the_scene_and_does_only_what_it_says(self) -> None:
        self.assertEqual(
            Act.model_validate({"action": "wave"}),
            Act(
                line=None,
                after=0,
                action="wave",
                go=None,
                face=None,
                look=None,
                expression=None,
                hands={},
                follow=None,
                sound=None,
            ),
        )

    def test_an_act_does_something(self) -> None:
        for field, value in (
            ("action", "wave"),
            ("go", {"x": 0.5}),
            ("face", "viewer"),
            ("look", "ahead"),
            ("expression", "happy"),
            ("hands", {"left": None}),
            ("follow", {"who": "max", "distance": 1}),
            ("sound", "bark"),
        ):
            with self.subTest(field=field):
                self.assertEqual(self.errors({field: value}), [])
        empty: list[dict[str, object]] = [{}, {"line": "l01", "after": 2}, {"hands": {}}]
        for nothing in empty:
            with self.subTest(nothing=nothing):
                self.assertEqual(self.errors(nothing), [("empty_act",)])
        with self.assertRaises(ValidationError) as caught:
            Act()
        self.assertEqual(
            caught.exception.errors()[0]["msg"],
            "needs an action, go, face, look, expression, hands, follow, or sound",
        )

    def test_who_follows_somebody_goes_nowhere_else(self) -> None:
        follow = {"who": "max", "distance": 1}
        self.assertEqual(
            self.errors({"follow": follow, "look": "max", "sound": "bark", "expression": "happy"}),
            [],
        )
        for field, value in (("action", "run"), ("go", {"x": 0.5}), ("face", "max")):
            with self.subTest(field=field), self.assertRaises(ValidationError) as caught:
                Act.model_validate({"follow": follow, field: value})
            self.assertEqual(caught.exception.errors()[0]["msg"], f"has either follow or {field}")

    def test_somebody_is_followed_at_40_centimetres_to_5_metres(self) -> None:
        for distance, kind in ((0.39, "greater_than_equal"), (5.1, "less_than_equal")):
            with self.subTest(distance=distance):
                self.assertEqual(
                    self.errors({"follow": {"who": "max", "distance": distance}}),
                    [("follow", "distance", kind)],
                )
        self.assertEqual(
            self.errors({"follow": {"who": "max"}}), [("follow", "distance", "missing")]
        )

    def test_an_act_never_starts_before_its_line(self) -> None:
        self.assertEqual(self.errors({"action": "wave", "after": 0}), [])
        self.assertEqual(
            self.errors({"action": "wave", "after": -0.1}), [("after", "greater_than_equal")]
        )

    def test_a_place_is_across_and_a_look_also_up(self) -> None:
        act = Act.model_validate(
            {"go": {"x": 2, "depth": 1}, "face": {"x": -1}, "look": {"x": 0, "y": 1}}
        )
        self.assertEqual(act.go, Place(x=2, depth=1))
        self.assertEqual(act.face, Place(x=-1, depth=None))
        self.assertEqual(act.look, Spot(x=0, depth=None, y=1))
        self.assertEqual(Act(face=Place(x=1), look=Spot(x=1)).look, Spot(x=1, y=None))
        for name in ("go", "face", "look"):
            with self.subTest(name=name):
                self.assertEqual(
                    self.errors({name: {"x": 2.5, "depth": -2}}),
                    [
                        (name, "[place]", "x", "less_than_equal"),
                        (name, "[place]", "depth", "greater_than_equal"),
                    ],
                )
                for place in ({}, {"depth": 1}, {"x": 0.5, "across": 1}):
                    self.assertEqual(self.errors({name: place}), [(name, "[place]", "x_or_across")])
                self.assertEqual(self.errors({name: {"across": -40}}), [])
                self.assertEqual(
                    self.errors({name: {"across": 40.1}}),
                    [(name, "[place]", "across", "less_than_equal")],
                )
        self.assertEqual(
            self.errors({"face": {"x": 0, "y": 0}}), [("face", "[place]", "y", "extra_forbidden")]
        )
        self.assertEqual(
            self.errors({"look": {"x": 0, "y": 1.1}}), [("look", "[place]", "y", "less_than_equal")]
        )

    def test_whatever_is_no_place_is_a_name(self) -> None:
        self.assertEqual(Act(face="half-left", look="max").face, "half-left")
        self.assertEqual(Act(go="gate").go, "gate")
        for name in ("go", "face", "look"):
            with self.subTest(name=name):
                self.assertEqual(
                    self.errors({name: "Left"}), [(name, "[name]", "string_pattern_mismatch")]
                )
                self.assertEqual(self.errors({name: 5}), [(name, "[name]", "string_type")])

    def test_hands_are_the_left_and_the_right_one(self) -> None:
        act = Act.model_validate({"hands": {"left": "open", "right": None}})
        self.assertEqual(act.hands, {"left": "open", "right": None})
        self.assertEqual(
            self.errors({"hands": {"both": "open"}}),
            [("hands", "both", "[key]", "literal_error")],
        )


class SoundTest(unittest.TestCase):
    def test_a_scene_is_quiet_unless_it_names_sounds(self) -> None:
        scene = Project.model_validate(minimal()).scenes[0]
        self.assertEqual((scene.ambience, scene.footsteps, scene.sounds), (None, None, []))

    def test_only_the_asset_of_a_sound_is_required(self) -> None:
        bark = {"asset": "bark"}
        document = with_scene(ambience=bark, footsteps=bark, sounds=[bark])
        scene = Project.model_validate(document).scenes[0]
        self.assertEqual(scene.ambience, Ambience(asset="bark", gain=0.15))
        self.assertEqual(scene.footsteps, Footsteps(asset="bark", gain=0.25))
        self.assertEqual(scene.sounds, [Sound(line=None, after=0.0, asset="bark", gain=0.5)])
        self.assertEqual(
            errors(with_scene(ambience={}, footsteps={}, sounds=[{}])),
            [
                (("scenes", 0, "ambience", "asset"), "missing"),
                (("scenes", 0, "footsteps", "asset"), "missing"),
                (("scenes", 0, "sounds", 0, "asset"), "missing"),
            ],
        )

    def test_every_gain_is_above_0_and_at_most_1(self) -> None:
        for gain, kinds in ((1, []), (0, ["greater_than"] * 3), (1.01, ["less_than_equal"] * 3)):
            with self.subTest(gain=gain):
                bark = {"asset": "bark", "gain": gain}
                document = with_scene(ambience=bark, footsteps=bark, sounds=[bark])
                self.assertEqual([kind for _, kind in errors(document)], kinds)

    def test_a_sound_never_starts_before_its_scene_or_line(self) -> None:
        self.assertEqual(
            errors(with_scene(sounds=[{"asset": "bark", "after": -0.1}])),
            [(("scenes", 0, "sounds", 0, "after"), "greater_than_equal")],
        )


class LineTest(unittest.TestCase):
    def test_a_line_is_spoken_by_a_character_or_narrated_by_a_voice(self) -> None:
        self.assertEqual(errors(with_line()), [])
        self.assertEqual(errors(with_line(voice=None, speaker="max")), [])

    def test_a_line_needs_exactly_one_of_speaker_or_voice(self) -> None:
        for fields in ({"speaker": "max"}, {"voice": None}):
            with self.subTest(fields=fields):
                self.assertEqual(
                    errors(with_line(**fields)), [(("scenes", 0, "lines", 0), "speaker_or_voice")]
                )

    def test_a_recorded_line_needs_neither_but_never_has_both(self) -> None:
        recording = {"file": "a.wav", "by": "ann"}
        for fields in ({"voice": None}, {}, {"voice": None, "speaker": "max"}):
            with self.subTest(fields=fields):
                self.assertEqual(errors(with_line(recording=recording, **fields)), [])
        self.assertEqual(
            errors(with_line(recording=recording, speaker="max")),
            [(("scenes", 0, "lines", 0), "speaker_or_voice")],
        )

    def test_a_recording_names_a_file_and_a_person_has_a_name_and_an_agreement(self) -> None:
        at = ("scenes", 0, "lines", 0, "recording")
        self.assertEqual(errors(with_line(recording={"by": "ann"})), [((*at, "file"), "missing")])
        document = minimal() | {"people": {"ann": {}}}
        self.assertEqual(
            errors(document),
            [(("people", "ann", "name"), "missing"), (("people", "ann", "agreed_to"), "missing")],
        )

    def test_hold_defaults_to_no_silence_and_cannot_be_negative(self) -> None:
        self.assertEqual(Project.model_validate(minimal()).scenes[0].lines[0].hold, 0.0)
        self.assertEqual(errors(with_line(hold=0.5)), [])
        self.assertEqual(
            errors(with_line(hold=-0.5)),
            [(("scenes", 0, "lines", 0, "hold"), "greater_than_equal")],
        )

    def test_text_must_not_be_blank(self) -> None:
        self.assertEqual(
            errors(with_line(text="")),
            [(("scenes", 0, "lines", 0, "text"), "string_pattern_mismatch")],
        )


class SceneTest(unittest.TestCase):
    def test_a_scene_without_lines_needs_a_minimum_length(self) -> None:
        self.assertEqual(errors(with_scene(lines=[])), [(("scenes", 0), "scene_length")])
        self.assertEqual(errors(with_scene(lines=[], min_duration=2)), [])

    def test_a_scene_with_lines_lasts_at_least_as_long_as_its_lines(self) -> None:
        scene = Project.model_validate(minimal()).scenes[0]
        self.assertEqual((scene.min_duration, scene.background, scene.elements), (0.0, None, []))

    def test_a_scene_has_an_environment_an_image_or_a_clip_behind_it(self) -> None:
        behind: dict[str, object] = {
            "environment": "forest@v2",
            "background": "paper",
            "background_video": {"asset": "forest"},
        }
        for name, value in behind.items():
            with self.subTest(name=name):
                self.assertEqual(errors(with_scene(**{name: value})), [])
                document = with_scene(**{**behind, name: None})
                self.assertEqual(errors(document), [(("scenes", 0), "one_background")])
        with self.assertRaisesRegex(
            ValidationError,
            "needs at most one of environment, background, and background_video",
        ):
            Project.model_validate(with_scene(**behind))
        self.assertEqual(
            errors(with_scene(environment="forest")),
            [(("scenes", 0, "environment"), "string_pattern_mismatch")],
        )

    def test_a_camera_needs_an_environment(self) -> None:
        self.assertEqual(errors(with_scene(environment="forest@v2", camera=[{}])), [])
        document = with_scene(camera=[{}])
        self.assertEqual(errors(document), [(("scenes", 0), "camera")])
        with self.assertRaisesRegex(ValidationError, "needs an environment for its camera"):
            Project.model_validate(document)

    def test_a_shot_keeps_what_it_does_not_say_and_takes_its_time(self) -> None:
        self.assertEqual(
            Shot(),
            Shot(line=None, after=0.0, frame=None, show=[], follow=False, seconds=1.5),
        )
        for fields, kind in (
            ({"after": -0.1}, "greater_than_equal"),
            ({"seconds": -0.1}, "greater_than_equal"),
            ({"seconds": 60.1}, "less_than_equal"),
            ({"frame": "far"}, "literal_error"),
        ):
            with self.subTest(fields=fields):
                document = with_scene(environment="forest@v2", camera=[fields])
                self.assertEqual(errors(document), [(("scenes", 0, "camera", 0, *fields), kind)])
        for seconds in (0, 60):
            self.assertEqual(Shot(seconds=seconds).seconds, seconds)

    def test_minimum_length_cannot_be_negative(self) -> None:
        self.assertEqual(
            errors(with_scene(min_duration=-1)),
            [(("scenes", 0, "min_duration"), "greater_than_equal")],
        )
