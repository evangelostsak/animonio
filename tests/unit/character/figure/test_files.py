import hashlib
import tempfile
import unittest
import wave
from pathlib import Path

from animonio.character.errors import CharacterError, FileProblem, file_problem
from animonio.character.figure.contract import (
    BONES,
    FEELINGS,
    FOUR_LEGGED,
    HAND_SHAPES,
    MOST_TRIANGLES,
    SHAPES,
    SKELETONS,
)
from animonio.character.figure.definition import Definition, Wardrobe
from animonio.character.figure.files import (
    NO_RELEASE,
    Figure,
    load_figure,
    open_figure,
    read_model,
    read_surface,
    source,
)
from animonio.character.figure.glb import NO_CHARACTER, surface
from animonio.spec.character import ModelSource
from tests.repository import ROOT
from tests.unit.character.figure.glbs import (
    BLENDER,
    SCRIPT,
    Data,
    add_mesh,
    animal,
    definition,
    glb,
    model,
    skeleton,
    wardrobe,
    write_figure,
)
from tests.unit.environment.worlds import model as thing

DUMMY = ROOT / "characters" / "dummy"
DOG = ROOT / "characters" / "companions" / "dummy"


def sound(file: str) -> Data:
    return {"file": file, "source": "Made for the test", "license": "MIT"}


def write_wave(path: Path, frames: int = 8, width: int = 2) -> None:
    path.parent.mkdir(exist_ok=True)
    with wave.open(str(path), "wb") as opened:
        opened.setnchannels(1)
        opened.setsampwidth(width)
        opened.setframerate(48000)
        opened.writeframes(bytes(frames * width))


def write_prop(directory: Path, name: str, changes: Data | None = None) -> None:
    folder = directory / "model" / "props"
    folder.mkdir(exist_ok=True)
    (folder / f"{name}.glb").write_bytes(glb(thing() | (changes or {}), b""))


class FigureTest(unittest.TestCase):
    store: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.store = Path(workspace.name)

    def problems(self, directory: Path) -> list[FileProblem]:
        with self.assertRaises(CharacterError) as raised:
            load_figure(directory, directory.name)
        return raised.exception.problems

    def failure(self, directory: Path) -> list[str]:
        return [str(problem).removeprefix(f"{directory}/") for problem in self.problems(directory)]


class LoadFigureTest(FigureTest):
    def test_a_valid_character_is_loaded_with_its_definition_and_wardrobe(self) -> None:
        directory = write_figure(self.store, "doll")
        figure = load_figure(directory, "doll")
        self.assertEqual(
            figure,
            Figure(
                "doll",
                directory,
                Definition.model_validate(definition()),
                Wardrobe.model_validate(wardrobe()),
            ),
        )
        self.assertEqual(figure.model, directory / "model" / "character.glb")
        self.assertEqual(
            figure.files,
            [
                directory / "character.yml",
                directory / "model" / "character.glb",
                directory / "model" / "outfits.json",
            ],
        )

    def test_the_dummy_is_valid_and_has_the_bones_shapes_and_groups_of_the_contract(self) -> None:
        figure = load_figure(DUMMY, "dummy")
        found = read_model(figure.model)
        self.assertEqual(set(found.bones), set(BONES))
        self.assertEqual(found.shapes, frozenset(SHAPES))
        self.assertLessEqual(set(figure.skeleton.empties), found.empties)
        self.assertEqual(set(figure.definition.expressions), set(FEELINGS))
        self.assertEqual(set(figure.definition.hands), set(HAND_SHAPES))

    def test_the_dummy_always_wears_a_watch_that_one_of_its_outfits_covers(self) -> None:
        figure = load_figure(DUMMY, "dummy")
        wardrobe = figure.wardrobe
        self.assertEqual(wardrobe.wears, ["watch"])
        self.assertEqual(
            {name: "watch" in wardrobe.worn(name, None) for name in wardrobe.outfits},
            {"plain": True, "winter": False},
        )
        self.assertEqual((list(wardrobe.accessories), list(figure.props)), (["hat"], ["flag"]))
        self.assertEqual(figure.files[-1], DUMMY / "model" / "props" / "flag.glb")

    def test_the_dummy_dog_is_valid_and_fulfils_the_contract_for_four_legs(self) -> None:
        figure = load_figure(DOG, "companions/dummy")
        found = read_model(figure.model)
        skeleton = SKELETONS[FOUR_LEGGED]
        self.assertEqual(figure.skeleton, skeleton)
        self.assertEqual(set(found.bones), set(skeleton.bones))
        self.assertEqual(found.shapes, frozenset(skeleton.shapes))
        self.assertLessEqual(set(skeleton.empties), found.empties)
        self.assertEqual(
            [path.relative_to(DOG).as_posix() for path in figure.files],
            [
                "character.yml",
                "model/character.glb",
                "model/outfits.json",
                "sounds/bark.wav",
                "sounds/howl.wav",
                "sounds/whine.wav",
            ],
        )

    def test_a_character_on_four_legs_is_held_to_its_own_contract(self) -> None:
        document = model(FOUR_LEGGED)
        names = [node["name"] for node in document["nodes"]]
        for name in ("jaw", "leftHindHock", "mouthGrip", "collarRing"):
            document["nodes"][names.index(name)]["name"] = f"{name}-2"
        document["meshes"][0]["extras"]["targetNames"].remove("mouth/pant")
        path = write_figure(self.store, "rex", animal(), gltf=document) / "model" / "character.glb"
        self.assertEqual(
            self.problems(self.store / "rex"),
            [
                file_problem(path, "lacks the bones jaw, leftHindHock"),
                file_problem(path, "lacks the shape keys mouth/pant"),
                file_problem(path, "lacks the empties mouthGrip, collarRing"),
            ],
        )

    def test_a_character_on_four_legs_has_no_hand_shapes_and_holds_nothing(self) -> None:
        document = animal(hands=definition()["hands"], props={"cup": {"hand": "open"}})
        directory = write_figure(self.store, "rex", document, gltf=model(FOUR_LEGGED))
        write_prop(directory, "cup")
        self.assertEqual(
            self.failure(directory),
            [
                "character.yml: hands: is only for a two-legged character",
                "character.yml: props: is only for a two-legged character",
            ],
        )
        document = animal(props={"cup": {"hand": "open"}})
        directory = write_figure(self.store, "max", document, gltf=model(FOUR_LEGGED))
        write_prop(directory, "cup")
        self.assertEqual(
            self.failure(directory), ["character.yml: props: is only for a two-legged character"]
        )

    def test_a_character_on_two_legs_marks_where_its_hands_hold_a_thing(self) -> None:
        document = model()
        names = [node["name"] for node in document["nodes"]]
        document["nodes"][names.index("leftGrip")]["name"] = "leftGrip.001"
        self.assertEqual(
            self.failure(write_figure(self.store, "doll", gltf=document)),
            ["model/character.glb: lacks the empties leftGrip"],
        )

    def test_the_things_that_a_character_holds_belong_to_its_files(self) -> None:
        props = {"flag": {"hand": "gripping"}, "cup": {"hand": "open"}}
        directory = write_figure(self.store, "doll", definition(props=props))
        for name in props:
            write_prop(directory, name)
        figure = load_figure(directory, "doll")
        folder = directory / "model" / "props"
        self.assertEqual(figure.props, {name: folder / f"{name}.glb" for name in props})
        self.assertEqual(figure.files[3:], [folder / "cup.glb", folder / "flag.glb"])

    def test_every_problem_of_a_thing_to_hold_is_named(self) -> None:
        props = {
            "flag": {"hand": "fist"},
            "cup": {"hand": "open"},
            "ball": {"hand": "open"},
            "kite": {"hand": "open"},
        }
        directory = write_figure(self.store, "doll", definition(props=props))
        write_prop(directory, "flag")
        write_prop(directory, "ball", {"scenes": []})
        write_prop(directory, "kite", {"nodes": []})
        self.assertEqual(
            self.failure(directory),
            [
                (
                    "character.yml: props.flag.hand: unknown hand shape 'fist', "
                    "expected one of: gripping, open, pointing, relaxed"
                ),
                f"model/props/ball.glb: {NO_RELEASE}",
                "model/props/cup.glb: cannot be read: No such file or directory",
                "model/props/kite.glb: holds no glTF 2.0 model",
            ],
        )

    def test_an_animal_that_makes_sounds_barks_and_whines(self) -> None:
        directory = write_figure(self.store, "rex", animal(), gltf=model(FOUR_LEGGED))
        self.assertEqual(load_figure(directory, "rex").definition.sounds, {})
        sounds = {"growl": sound("sounds/growl.wav")}
        directory = write_figure(self.store, "max", animal(sounds=sounds), gltf=model(FOUR_LEGGED))
        write_wave(directory / "sounds" / "growl.wav")
        self.assertEqual(
            self.failure(directory),
            ["character.yml: sounds: lacks bark", "character.yml: sounds: lacks whine"],
        )

    def test_a_sound_is_a_wave_file_with_16_bits_below_sounds(self) -> None:
        sounds = {
            name: sound(file)
            for name, file in (
                ("good", "sounds/good.wav"),
                ("again", "sounds/good.wav"),
                ("away", "model/away.wav"),
                ("packed", "sounds/packed.mp3"),
                ("lost", "sounds/lost.wav"),
                ("broken", "sounds/broken.wav"),
                ("cut", "sounds/cut.wav"),
                ("coarse", "sounds/coarse.wav"),
                ("silent", "sounds/silent.wav"),
            )
        }
        directory = write_figure(self.store, "doll", definition(sounds=sounds))
        write_wave(directory / "sounds" / "good.wav", frames=1)
        write_wave(directory / "sounds" / "coarse.wav", width=1)
        write_wave(directory / "sounds" / "silent.wav", frames=0)
        (directory / "sounds" / "broken.wav").write_bytes(b"no sound, but long enough")
        (directory / "sounds" / "cut.wav").write_bytes(b"")
        self.assertEqual(
            self.failure(directory),
            [
                "character.yml: sounds.away.file: must be a .wav file below sounds/",
                "sounds/broken.wav: is not a WAV file with uncompressed samples",
                "sounds/coarse.wav: must have 16 bits per sample",
                "sounds/cut.wav: is not a WAV file with uncompressed samples",
                "sounds/lost.wav: cannot be read: No such file or directory",
                "character.yml: sounds.packed.file: must be a .wav file below sounds/",
                "sounds/silent.wav: is empty",
            ],
        )
        self.assertEqual(
            open_figure(directory, "doll").files[3:],
            [directory / file for file in sorted({made["file"] for made in sounds.values()})],
        )

    def test_every_missing_bone_and_shape_key_is_named(self) -> None:
        document = model()
        names = list(BONES)
        document["nodes"][names.index("neck")]["name"] = "Neck"
        document["nodes"][names.index("rightFoot")]["name"] = "right-foot"
        document["meshes"][0]["extras"]["targetNames"] = [
            name for name in SHAPES if name not in {"mouth/g", "look/down"}
        ]
        directory = write_figure(self.store, "doll", gltf=document)
        path = directory / "model" / "character.glb"
        self.assertEqual(
            self.problems(directory),
            [
                file_problem(path, "lacks the bones neck, rightFoot"),
                file_problem(path, "lacks the shape keys mouth/g, look/down"),
            ],
        )

    def test_objects_and_a_missing_blender_release_are_reported_for_the_model(self) -> None:
        self.assertEqual(
            NO_RELEASE,
            "does not say which Blender release built it; "
            "its script has to set the scene property blender",
        )
        for name, scene in (("none", {}), ("empty", {"extras": {"blender": ""}})):
            with self.subTest(name=name):
                document = model() | {"scenes": [scene]}
                add_mesh(document, None, 1, (0, 0, 0), (1, 1, 1), name="stray")
                directory = write_figure(self.store, name, gltf=document)
                path = directory / "model" / "character.glb"
                self.assertEqual(
                    self.problems(directory),
                    [
                        file_problem(path, "object stray names no group"),
                        file_problem(path, NO_RELEASE),
                    ],
                )

    def test_the_definition_has_every_feeling_and_hand_shape(self) -> None:
        document = definition()
        del document["expressions"]["sad"]
        del document["expressions"]["afraid"]
        del document["hands"]["gripping"]
        self.assertEqual(
            self.failure(write_figure(self.store, "doll", document)),
            [
                "character.yml: expressions: lacks sad",
                "character.yml: expressions: lacks afraid",
                "character.yml: hands: lacks gripping",
            ],
        )

    def test_an_expression_names_shape_keys_that_the_model_has(self) -> None:
        document = definition()
        document["expressions"]["calm"] = {}
        document["expressions"]["shy"] = {"brows": "raised", "mouth": "a"}
        document["expressions"]["sly"] = {"brows": "happy", "mouth": "smirk"}
        self.assertEqual(
            self.failure(write_figure(self.store, "doll", document)),
            [
                "character.yml: expressions.shy.brows: the model has no shape key brows/raised",
                "character.yml: expressions.sly.mouth: the model has no shape key mouth/smirk",
            ],
        )

    def test_a_wardrobe_names_groups_that_the_model_has(self) -> None:
        outfits = wardrobe(
            always=["body", "hair"],
            wears=["watch"],
            outfits={"plain": {"shows": ["tunic", "tunik", "coat"], "accessories": ["hat"]}},
            accessories={"hat": {"shows": ["hat", "feather"], "hides": ["curls", "tunic"]}},
        )
        self.assertEqual(
            self.failure(write_figure(self.store, "doll", outfits=outfits)),
            [
                "model/outfits.json: always: the model has no group hair",
                "model/outfits.json: wears: the model has no group watch",
                "model/outfits.json: outfits.plain.shows: the model has no group tunik",
                "model/outfits.json: accessories.hat.shows: the model has no group feather",
                "model/outfits.json: accessories.hat.hides: the model has no group curls",
            ],
        )

    def test_a_wardrobe_always_shows_the_body_and_knows_its_accessories(self) -> None:
        outfits = wardrobe(
            always=["tunic"],
            outfits={
                "plain": {"shows": ["body"], "accessories": ["hat"]},
                "party": {"shows": ["coat"], "accessories": ["hat", "bow"]},
            },
        )
        self.assertEqual(
            self.failure(write_figure(self.store, "doll", outfits=outfits)),
            [
                "model/outfits.json: always: lacks body",
                "model/outfits.json: outfits.party.accessories: unknown accessory 'bow'",
            ],
        )

    def test_an_outfit_covers_only_what_the_character_always_wears(self) -> None:
        outfits = wardrobe(
            wears=["hat"],
            outfits={
                "plain": {"shows": ["coat"], "covers": ["hat"], "accessories": []},
                "party": {"shows": ["tunic"], "covers": ["hat", "coat"], "accessories": []},
            },
        )
        self.assertEqual(
            self.failure(write_figure(self.store, "doll", outfits=outfits)),
            ["model/outfits.json: outfits.party.covers: wears does not list coat"],
        )

    def test_a_group_that_nothing_shows_is_named(self) -> None:
        document = model()
        add_mesh(document, "scarf", 1, (0, 0, 0), (1, 1, 1))
        add_mesh(document, "watch", 1, (0, 0, 0), (1, 1, 1))
        outfits = wardrobe(
            wears=["watch"],
            outfits={"plain": {"shows": [], "covers": ["watch"], "accessories": []}},
        )
        directory = write_figure(self.store, "doll", outfits=outfits, gltf=document)
        path = directory / "model" / "outfits.json"
        self.assertEqual(
            self.problems(directory),
            [
                file_problem(path, f"no outfit and no accessory shows the group {group}")
                for group in ("tunic", "coat", "scarf", "watch")
            ],
        )
        outfits["outfits"]["plain"] = {"shows": ["tunic", "coat", "scarf"], "accessories": []}
        directory = write_figure(self.store, "max", outfits=outfits, gltf=document)
        self.assertEqual(load_figure(directory, "max").wardrobe.wears, ["watch"])

    def test_an_outfit_shows_at_most_100_000_triangles_with_its_accessories(self) -> None:
        self.assertEqual(MOST_TRIANGLES, 100_000)
        document = skeleton()
        add_mesh(document, "body", 60_000, (0, 0, 0), (1, 1, 1))
        document["meshes"][0]["extras"] = {"targetNames": list(SHAPES)}
        add_mesh(document, "tunic", 40_000, (0, 0, 0), (1, 1, 1))
        add_mesh(document, "hat", 40_001, (0, 0, 0), (1, 1, 1))
        outfits = wardrobe(
            outfits={
                "plain": {"shows": ["tunic"], "accessories": []},
                "winter": {"shows": ["tunic"], "accessories": ["hat"]},
            }
        )
        problem = "outfits.winter: shows 100,001 triangles, but at most 100,000 may show"
        self.assertEqual(
            self.failure(write_figure(self.store, "doll", outfits=outfits, gltf=document)),
            [f"model/outfits.json: {problem}"],
        )

    def test_the_script_the_definition_the_model_and_the_outfits_are_reported_in_order(
        self,
    ) -> None:
        document = definition()
        del document["hands"]["open"]
        document["props"] = {"cup": {"hand": "relaxed"}}
        outfits = wardrobe(wears=["hood"])
        directory = write_figure(self.store, "doll", document, outfits, model() | {"scenes": []})
        (directory / "model" / "build.py").unlink()
        problems = self.failure(directory)
        self.assertEqual(
            [problem.partition(": ")[0] for problem in problems],
            [
                "model/build.py",
                "character.yml",
                "model/character.glb",
                "model/outfits.json",
                "model/props/cup.glb",
            ],
        )
        self.assertEqual(problems[0], "model/build.py: is missing")

    def test_a_model_that_cannot_be_read_stops_the_check(self) -> None:
        directory = write_figure(self.store, "doll")
        path = directory / "model" / "character.glb"
        path.write_bytes(b"broken")
        self.assertEqual(
            self.failure(directory), ["model/character.glb: is not a GLB file of glTF 2.0"]
        )
        path.unlink()
        self.assertEqual(
            self.failure(directory),
            ["model/character.glb: cannot be read: No such file or directory"],
        )


class SurfaceTest(FigureTest):
    def test_the_surface_of_an_outfit_lies_around_the_bones_that_move_it(self) -> None:
        figure = load_figure(DUMMY, "dummy")
        bones = read_model(figure.model).bones
        for outfit in figure.wardrobe.outfits:
            with self.subTest(outfit):
                worn = figure.wardrobe.worn(outfit, None)
                found = read_surface(figure, worn)
                self.assertEqual(found.keys(), surface(figure.model.read_bytes(), worn).keys())
                for side in ("left", "right"):
                    foot = found[f"{side}Foot"]
                    ankle = bones[f"{side}Foot"]
                    self.assertLess(abs(foot[:, 1].min()), 0.001)
                    self.assertTrue(foot[:, 0].min() < ankle[0] < foot[:, 0].max())
                    self.assertTrue(foot[:, 2].min() < ankle[2] < foot[:, 2].max())

    def test_a_model_without_a_skin_is_reported_with_its_path(self) -> None:
        directory = write_figure(self.store, "doll")
        with self.assertRaises(CharacterError) as raised:
            read_surface(load_figure(directory, "doll"), frozenset({"body"}))
        path = directory / "model" / "character.glb"
        self.assertEqual(raised.exception.problems, [file_problem(path, NO_CHARACTER)])


class OpenFigureTest(FigureTest):
    def test_the_model_is_not_opened(self) -> None:
        directory = write_figure(self.store, "doll")
        (directory / "model" / "character.glb").unlink()
        figure = open_figure(directory, "other")
        self.assertEqual((figure.id, figure.directory), ("other", directory))

    def test_a_definition_or_wardrobe_with_mistakes_is_reported_with_its_path(self) -> None:
        directory = write_figure(self.store, "doll", outfits=wardrobe(outfits={}))
        problem = "Dictionary should have at least 1 item after validation, not 0"
        self.assertEqual(self.failure(directory), [f"model/outfits.json: outfits: {problem}"])
        (directory / "character.yml").write_text("kind: 3d\n", encoding="utf-8")
        self.assertEqual(self.failure(directory)[0], "character.yml: name: is required")


class SourceTest(FigureTest):
    def test_the_release_and_the_digest_of_every_script_are_recorded(self) -> None:
        directory = write_figure(self.store, "doll")
        (directory / "model" / "a head.py").write_bytes(b"head")
        (directory / "model" / "stage.js").write_bytes(b"stage")
        found = source(load_figure(directory, "doll"))
        self.assertEqual(
            found,
            ModelSource(
                blender=BLENDER,
                scripts={
                    "a head.py": hashlib.sha256(b"head").hexdigest(),
                    "build.py": hashlib.sha256(SCRIPT).hexdigest(),
                },
            ),
        )
        self.assertEqual(list(found.scripts), ["a head.py", "build.py"])

    def test_a_release_with_a_suffix_is_recorded_as_blender_names_it(self) -> None:
        document: Data = model() | {"scenes": [{"extras": {"blender": "5.4.0 Alpha"}}]}
        directory = write_figure(self.store, "doll", gltf=document)
        self.assertEqual(source(load_figure(directory, "doll")).blender, "5.4.0 Alpha")
