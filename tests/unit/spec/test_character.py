import unittest
from typing import Any

from pydantic import ValidationError

from animonio.spec.character import (
    Definition,
    Made,
    Manifest,
    ModelSource,
    ModelVersion,
    Point,
    Provenance,
)
from tests.unit.character.samples.drawings import definition

DIGEST = "0" * 64


def errors(model: type[Definition | Manifest], document: object) -> list[tuple[object, ...]]:
    try:
        model.model_validate(document)
    except ValidationError as error:
        return [(*details["loc"], details["type"]) for details in error.errors()]
    return []


def manifest(**fields: object) -> dict[str, Any]:
    document: dict[str, Any] = {
        "character": "max",
        "version": 2,
        "animonio": "0.1.0",
        "input": {"recipe": "max"},
        "provenance": {},
        "files": {"character.yml": DIGEST, "layers/mouth/a.svg": DIGEST},
    }
    document.update(fields)
    return document


class DefinitionTest(unittest.TestCase):
    def test_a_complete_definition_is_valid_and_has_no_provenance_by_default(self) -> None:
        character = Definition.model_validate(definition())
        self.assertEqual(character.anchors.mouth, Point(x=32.0, y=30.0))
        self.assertEqual(character.provenance, Provenance(models=[], seeds=[], workflows={}))

    def test_name_kind_input_voice_canvas_format_and_anchors_are_required(self) -> None:
        self.assertEqual(
            errors(Definition, {}),
            [
                (field, "missing")
                for field in (
                    "name",
                    "kind",
                    "input",
                    "voice",
                    "canvas",
                    "layer_format",
                    "anchors",
                )
            ],
        )

    def test_every_anchor_is_required(self) -> None:
        self.assertEqual(
            errors(Definition, definition(anchors={})),
            [("anchors", anchor, "missing") for anchor in ("head_pivot", "eyes", "mouth")],
        )

    def test_kind_and_layer_format_come_from_fixed_lists(self) -> None:
        for kind in ("recipe", "generated", "puppet", "portrait"):
            with self.subTest(kind=kind):
                self.assertEqual(errors(Definition, definition(kind=kind)), [])
        for layer_format in ("svg", "png", "webp"):
            with self.subTest(layer_format=layer_format):
                self.assertEqual(errors(Definition, definition(layer_format=layer_format)), [])
        self.assertEqual(
            errors(Definition, definition(kind="drawn", layer_format="jpg")),
            [("kind", "literal_error"), ("layer_format", "literal_error")],
        )

    def test_the_creation_input_holds_any_yaml_values_but_not_nothing(self) -> None:
        nested = {"description": "a fox", "references": ["a.png"], "strength": 0.5, "seed": None}
        self.assertEqual(errors(Definition, definition(input=nested)), [])
        self.assertEqual(errors(Definition, definition(input={})), [("input", "too_short")])

    def test_the_canvas_is_a_positive_pixel_size_up_to_8192(self) -> None:
        self.assertEqual(errors(Definition, definition(canvas={"width": 8192, "height": 1})), [])
        self.assertEqual(
            errors(Definition, definition(canvas={"width": 0, "height": 8193})),
            [("canvas", "width", "greater_than"), ("canvas", "height", "less_than_equal")],
        )

    def test_anchors_are_points_at_or_right_of_and_below_the_origin(self) -> None:
        anchors = definition()["anchors"] | {"eyes": {"x": -1, "y": 0.5}}
        self.assertEqual(
            errors(Definition, definition(anchors=anchors)),
            [("anchors", "eyes", "x", "greater_than_equal")],
        )

    def test_provenance_records_models_seeds_and_workflow_digests(self) -> None:
        provenance = {
            "models": [{"name": "flux2-klein", "version": "4b-1.0"}],
            "seeds": [0, 7],
            "workflows": {"cutout": DIGEST},
        }
        character = Definition.model_validate(definition(provenance=provenance))
        self.assertEqual(
            character.provenance,
            Provenance(
                models=[ModelVersion(name="flux2-klein", version="4b-1.0")],
                seeds=[0, 7],
                workflows={"cutout": DIGEST},
            ),
        )
        self.assertEqual(
            errors(Definition, definition(provenance={"seeds": [-1]})),
            [("provenance", "seeds", 0, "greater_than_equal")],
        )

    def test_provenance_records_the_workflow_prompt_and_seed_of_every_generated_layer(
        self,
    ) -> None:
        made = {"workflow": "edit-in-place", "prompt": "Close the eyes.", "seed": 0}
        layers = dict.fromkeys(("body", "eyes-closed", "mouth/a", "poses/point-left"), made)
        character = Definition.model_validate(definition(provenance={"layers": layers}))
        self.assertEqual(
            character.provenance.layers["mouth/a"],
            Made(workflow="edit-in-place", prompt="Close the eyes.", seed=0),
        )
        self.assertEqual(list(character.provenance.layers), list(layers))
        self.assertEqual(
            errors(Definition, definition(provenance={"layers": {"poses/wave": {}}})),
            [
                ("provenance", "layers", "poses/wave", field, "missing")
                for field in ("workflow", "prompt", "seed")
            ],
        )
        broken = {"workflow": "Edit", "prompt": " ", "seed": -1}
        self.assertEqual(
            errors(Definition, definition(provenance={"layers": {"body": broken}})),
            [
                ("provenance", "layers", "body", "workflow", "string_pattern_mismatch"),
                ("provenance", "layers", "body", "prompt", "string_pattern_mismatch"),
                ("provenance", "layers", "body", "seed", "greater_than_equal"),
            ],
        )

    def test_a_layer_name_is_a_name_or_a_folder_and_a_name(self) -> None:
        made = {"workflow": "edit-in-place", "prompt": "Wave.", "seed": 1}
        for name in ("Body", "mouth/", "/a", "poses/wave/left", "mouth/a.png", "eyes--open"):
            with self.subTest(name=name):
                self.assertEqual(
                    errors(Definition, definition(provenance={"layers": {name: made}})),
                    [("provenance", "layers", name, "[key]", "string_pattern_mismatch")],
                )

    def test_unknown_fields_are_rejected(self) -> None:
        self.assertEqual(
            errors(Definition, definition(colour="red")), [("colour", "extra_forbidden")]
        )


class ManifestTest(unittest.TestCase):
    def test_a_manifest_names_the_version_and_the_hash_of_every_file(self) -> None:
        frozen = Manifest.model_validate(manifest())
        self.assertEqual((frozen.character, frozen.version), ("max", 2))
        self.assertEqual(set(frozen.files), {"character.yml", "layers/mouth/a.svg"})

    def test_only_a_3d_character_has_a_model_with_its_release_and_scripts(self) -> None:
        self.assertIsNone(Manifest.model_validate(manifest()).model)
        self.assertIsNone(Manifest.model_validate(manifest(model=None)).model)
        source = {"blender": "5.4.0 Alpha", "scripts": {"build.py": DIGEST}}
        self.assertEqual(
            Manifest.model_validate(manifest(model=source)).model,
            ModelSource(blender="5.4.0 Alpha", scripts={"build.py": DIGEST}),
        )
        self.assertEqual(
            errors(Manifest, manifest(model={})),
            [("model", "blender", "missing"), ("model", "scripts", "missing")],
        )
        self.assertEqual(
            errors(Manifest, manifest(model={"blender": " ", "scripts": {}})),
            [
                ("model", "blender", "string_pattern_mismatch"),
                ("model", "scripts", "too_short"),
            ],
        )
        self.assertEqual(
            errors(Manifest, manifest(model=source | {"scripts": {"build.py": "0"}})),
            [("model", "scripts", "build.py", "string_pattern_mismatch")],
        )

    def test_versions_start_at_one_and_a_manifest_lists_files(self) -> None:
        self.assertEqual(
            errors(Manifest, manifest(version=0, files={})),
            [("version", "greater_than_equal"), ("files", "too_short")],
        )

    def test_file_paths_stay_inside_the_version_directory(self) -> None:
        for path in ("../character.yml", "/etc/passwd", "layers/../x.svg", "Layers/a.svg"):
            with self.subTest(path=path):
                self.assertEqual(
                    errors(Manifest, manifest(files={path: DIGEST})),
                    [("files", path, "[key]", "string_pattern_mismatch")],
                )

    def test_hashes_are_sha_256_hex_digests(self) -> None:
        self.assertEqual(
            errors(Manifest, manifest(files={"character.yml": "A" * 64})),
            [("files", "character.yml", "string_pattern_mismatch")],
        )
