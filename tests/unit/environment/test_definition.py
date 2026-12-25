import unittest

from pydantic import ValidationError

from animonio.environment.definition import Environment, Making, Manifest, Thing
from animonio.spec.problems import from_validation_error
from tests.unit.environment.worlds import DIGEST, DRAWN, GENERATED, Data, definition


def problems(model: type[Environment | Making | Manifest | Thing], document: Data) -> list[str]:
    try:
        model.model_validate(document)
    except ValidationError as error:
        return [str(problem) for problem in from_validation_error(error)]
    return []


class EnvironmentTest(unittest.TestCase):
    def test_a_full_environment_is_read(self) -> None:
        environment = Environment.model_validate(definition())
        self.assertEqual((environment.name, environment.edges.left), ("Meadow", 9))
        self.assertEqual((environment.ground.picture, environment.ground.tile), ("grass", 2))
        self.assertEqual(environment.things["mill"].after_end, "hold")

    def test_pictures_places_and_things_are_optional(self) -> None:
        document = definition(ground={"colour": "#80b070"}, backdrop={"colour": "#a0d0f0"})
        del document["places"], document["things"]
        environment = Environment.model_validate(document)
        self.assertEqual((environment.places, environment.things), ({}, {}))
        self.assertEqual((environment.ground.picture, environment.ground.tile), (None, None))
        self.assertIsNone(environment.backdrop.picture)

    def test_every_measure_has_its_limits(self) -> None:
        for section, field, inside, outside in (
            ("edges", "left", (0.1, 40), (0, 40.1)),
            ("edges", "right", (0.1, 40), (0, 40.1)),
            ("edges", "back", (0.1, 40), (0, 40.1)),
            ("edges", "front", (0.1, 40), (0, 40.1)),
            ("edges", "top", (0.1, 40), (0, 40.1)),
            ("ground", "tile", (0.1, 40), (0, 40.1)),
            ("light", "side", (-180, 180), (-180.1, 180.1)),
            ("light", "height", (15, 90), (14.9, 90.1)),
            ("light", "strength", (0, 5), (-0.1, 5.1)),
            ("light", "fill", (0, 5), (-0.1, 5.1)),
            ("light", "shadow", (0, 1), (-0.1, 1.1)),
        ):
            for value in (*inside, *outside):
                with self.subTest(section=section, field=field, value=value):
                    document = definition()
                    document[section][field] = value
                    found = problems(Environment, document)
                    self.assertEqual(
                        [line.split(":")[0] for line in found],
                        [] if value in inside else [f"{section}.{field}"],
                    )

    def test_a_colour_is_six_hex_digits(self) -> None:
        document = definition(backdrop={"colour": "blue"})
        self.assertEqual(
            problems(Environment, document),
            [
                (
                    "backdrop.colour: must be a colour as # and six lowercase hex digits, such as "
                    "#2e8b57"
                )
            ],
        )


class ThingTest(unittest.TestCase):
    def test_a_thing_stands_on_the_ground_and_faces_the_viewer_by_default(self) -> None:
        thing = Thing.model_validate({"model": "tree", "across": 0, "depth": 0, "height": 1})
        self.assertEqual((thing.lift, thing.turn, thing.fps), (0, 0, None))
        self.assertEqual((thing.picture, thing.clip, thing.after_end), (None, None, "loop"))

    def test_a_thing_shows_exactly_one_file(self) -> None:
        place = {"across": 0, "depth": 0, "height": 1}
        message = ["needs exactly one of model, picture, or clip"]
        for shown, expected in (
            ({}, message),
            ({"model": "a"}, []),
            ({"picture": "a"}, []),
            ({"clip": "a"}, []),
            ({"model": "a", "picture": "a"}, message),
            ({"model": "a", "picture": "a", "clip": "a"}, message),
        ):
            with self.subTest(shown=shown):
                self.assertEqual(problems(Thing, place | shown), expected)

    def test_every_measure_has_its_limits(self) -> None:
        for field, inside, outside in (
            ("across", (-40, 40), (-40.1, 40.1)),
            ("depth", (-40, 40), (-40.1, 40.1)),
            ("height", (0.1, 40), (0, 40.1)),
            ("lift", (0, 40), (-0.1, 40.1)),
            ("turn", (-180, 180), (-180.1, 180.1)),
            ("fps", (0.1, 120), (0, 120.1)),
        ):
            for value in (*inside, *outside):
                with self.subTest(field=field, value=value):
                    document = {"clip": "a", "across": 0, "depth": 0, "height": 1, field: value}
                    self.assertEqual(
                        [line.split(":")[0] for line in problems(Thing, document)],
                        [] if value in inside else [field],
                    )


class MakingTest(unittest.TestCase):
    def test_a_record_names_a_workflow_or_who_drew_it(self) -> None:
        message = ["needs exactly one of generated or drawn"]
        for document, expected in (
            (DRAWN, []),
            (GENERATED, []),
            ({}, message),
            (DRAWN | GENERATED, message),
        ):
            with self.subTest(document=document):
                self.assertEqual(problems(Making, document), expected)

    def test_the_values_of_a_run_keep_their_types(self) -> None:
        generated = Making.model_validate(GENERATED).generated
        self.assertIsNotNone(generated)
        if generated is not None:
            self.assertEqual(
                [type(value) for value in generated.inputs.values()], [str, int, float]
            )

    def test_a_seed_is_not_negative(self) -> None:
        for seed, expected in ((0, []), (-1, ["generated.seed"])):
            with self.subTest(seed=seed):
                document = {"generated": GENERATED["generated"] | {"seed": seed}}
                found = [line.split(":")[0] for line in problems(Making, document)]
                self.assertEqual(found, expected)


class ManifestTest(unittest.TestCase):
    def test_a_version_starts_at_one_and_lists_its_files(self) -> None:
        document: Data = {
            "environment": "meadow",
            "version": 1,
            "animonio": "0.1.0",
            "models": {"tree": {"blender": "5.3.1", "scripts": {"build.py": DIGEST}}},
            "made": {"pictures/sky.yml": DRAWN},
            "files": {"environment.yml": DIGEST},
        }
        self.assertEqual(problems(Manifest, document), [])
        for field, value in (("version", 0), ("files", {})):
            with self.subTest(field=field):
                found = problems(Manifest, document | {field: value})
                self.assertEqual([line.split(":")[0] for line in found], [field])
