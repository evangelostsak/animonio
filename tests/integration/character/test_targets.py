import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Iterable
from pathlib import Path

from tests.repository import ROOT

GZIP = b"\x1f\x8b"
MADE = "videos/tour.mp4"
OWN = ("actions", "movements", "situations")
FROZEN = ("companions/rex/v1", "max/v1", "max/v2", "max/v10")
UNFROZEN = (
    "notes.txt",
    "companions/photo.jpg",
    "companions/rex/model/build.py",
    "max/photo.jpg",
    "max/model/build.py",
    "max/model/character.glb",
    "max/v0/manifest.yml",
    "max/v3/character.glb",
    "max/v1-draft/manifest.yml",
    "max/drafts/v1/manifest.yml",
)
DOCKER = """#!/bin/sh
printf '%s\\n' "$*" >> docker-commands
if [ "$1" = image ]; then exit {inspected}; fi
"""
WORKER = """#!/bin/sh
while [ "$1" != worker ]; do shift; done
shift
exec "$@"
"""
RENDERER = """#!/bin/sh
printf '%s\\n' "$@" > animonio-arguments
while [ "$1" != --output ]; do shift; done
printf video > "$2"
"""
UV = f"""#!/bin/sh
printf '%s\\n' "$@" > uv-arguments
while [ "$1" != python ]; do shift; done
shift
exec {sys.executable} "$@"
"""
BUILD = """import json
import os
import sys
from pathlib import Path

import shapes

Path(sys.argv[1]).write_text(json.dumps([shapes.HEAD, os.environ["BLENDER_USER_RESOURCES"]]))
"""
BUILD_MANY = """import sys
from pathlib import Path

for name in ("tree", "wheel"):
    (Path(sys.argv[1]) / f"{name}.glb").write_text(name)
"""


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def tree(directory: Path) -> dict[str, tuple[int, int, bytes]]:
    return {
        path.relative_to(directory).as_posix(): (
            path.stat().st_mode,
            int(path.stat().st_mtime) if path.is_file() else 0,
            path.read_bytes() if path.is_file() else b"",
        )
        for path in directory.rglob("*")
    }


def files(directory: Path) -> list[str]:
    return sorted(
        path.relative_to(directory).as_posix() for path in directory.rglob("*") if path.is_file()
    )


class CharacterTargetTest(unittest.TestCase):
    checkout: Path
    workspace: Path
    programs: Path
    characters: Path

    def setUp(self) -> None:
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.checkout = Path(root.name) / "checkout"
        self.workspace = Path(root.name) / "mine"
        self.programs = Path(root.name) / "programs"
        self.characters = self.workspace / "characters"
        write(self.workspace / "workspace.yml", "format: 1\n")
        for name in ("Makefile", "cache/hosts.txt"):
            target = self.checkout / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, target)

    def program(self, name: str, script: str) -> None:
        write(self.programs / name, script).chmod(0o755)

    def make(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["make", "--no-print-directory", "WORKSPACE=../mine", *arguments],
            cwd=self.checkout,
            env={**os.environ, "PATH": f"{self.programs}{os.pathsep}{os.environ['PATH']}"},
            capture_output=True,
            check=False,
            text=True,
        )

    def refused(self, message: str, *arguments: str) -> None:
        result = self.make(*arguments)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(message, result.stderr)
        self.assertEqual(result.stdout, "")


class CharacterVariableTest(CharacterTargetTest):
    def test_every_target_names_the_variable_it_misses(self) -> None:
        for target, given, missing in (
            ("character-build", (), "CHARACTER"),
            ("character-sheet", (), "CHARACTER"),
            ("character-sheet", ("CHARACTER=max",), "OUTPUT"),
            ("action-sheet", (), "CHARACTER"),
            ("action-sheet", ("CHARACTER=max",), "ACTION"),
            ("action-sheet", ("CHARACTER=max", "ACTION=walk"), "OUTPUT"),
            ("character-pack", ("CHARACTER=max",), "ARCHIVE"),
            ("character-unpack", ("CHARACTER=max",), "ARCHIVE"),
            ("character-deploy", ("CHARACTER=max",), "INVENTORY"),
            (
                "character-deploy",
                ("CHARACTER=max", "INVENTORY=production"),
                "VAULT_PASSWORD_FILE",
            ),
            (
                "character-deploy",
                (
                    *("CHARACTER=max", "INVENTORY=production"),
                    *("VAULT_PASSWORD_FILE=password", "SSH_AUTH_SOCK="),
                ),
                "SSH_AUTH_SOCK",
            ),
            ("environment-deploy", (), "ENVIRONMENT"),
            ("environment-deploy", ("ENVIRONMENT=mill",), "INVENTORY"),
            ("project-deploy", (), "PROJECT"),
        ):
            with self.subTest(target=target, missing=missing):
                self.refused(
                    f"{missing} is required: run 'make {target} {missing}=<value>'", target, *given
                )

    def test_a_character_outside_the_characters_folder_is_refused(self) -> None:
        outside = ("../max", "/etc", "max/", ".", "-x", "a/b", "a/b/c", "max_1", "max;id")
        for character in (*outside, "companions", "companions/", "companions/a/b"):
            with self.subTest(character=character):
                self.refused(
                    "CHARACTER must be a folder below characters/ such as dummy or "
                    f"companions/dummy; got {character}",
                    "character-pack",
                    f"CHARACTER={character}",
                    "ARCHIVE=max.tar",
                )


class CharacterBuildTest(CharacterTargetTest):
    def test_the_script_writes_the_model_next_to_it_and_leaves_nothing_else_there(self) -> None:
        self.program("uv", UV)
        for character in ("max", "companions/rex"):
            with self.subTest(character=character):
                model = self.characters / character / "model"
                write(model / "build.py", BUILD)
                write(model / "shapes.py", 'HEAD = "round"\n')
                result = self.make("character-build", f"CHARACTER={character}")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(files(model), ["build.py", "character.glb", "shapes.py"])
                self.assertEqual(
                    json.loads((model / "character.glb").read_text(encoding="utf-8")),
                    ["round", str(self.checkout / "build" / "blender")],
                )

    def test_a_second_script_writes_the_things_that_the_character_holds(self) -> None:
        self.program("uv", UV)
        model = self.characters / "max" / "model"
        write(model / "build.py", BUILD)
        write(model / "shapes.py", 'HEAD = "round"\n')
        write(model / "props.py", BUILD_MANY)
        for number in (1, 2):
            with self.subTest(number=number):
                result = self.make("character-build", "CHARACTER=max")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(
                    files(model),
                    [
                        *("build.py", "character.glb"),
                        *("props.py", "props/tree.glb", "props/wheel.glb", "shapes.py"),
                    ],
                )

    def test_blender_and_everything_it_brings_along_are_pinned(self) -> None:
        self.program("uv", UV)
        model = self.characters / "max" / "model"
        write(model / "build.py", BUILD)
        write(model / "shapes.py", 'HEAD = "round"\n')
        self.make("character-build", "CHARACTER=max")
        arguments = (self.checkout / "uv-arguments").read_text(encoding="utf-8").splitlines()
        self.assertEqual(arguments[:4], ["run", "--no-project", "--python", "3.13"])
        self.assertEqual((arguments[4], arguments[6]), ("--exclude-newer", "--with"))
        self.assertRegex(arguments[5], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
        self.assertRegex(arguments[7], r"^bpy==\d+\.\d+\.\d+$")

    def test_a_character_without_a_script_is_refused(self) -> None:
        write(self.characters / "max" / "character.yml", "name: Max\n")
        self.refused(
            "/characters/max/model/build.py is missing: only a 3D character has a model to build",
            "character-build",
            "CHARACTER=max",
        )


class EnvironmentBuildTest(CharacterTargetTest):
    def test_the_script_gets_the_folder_that_it_writes_every_model_to(self) -> None:
        self.program("uv", UV)
        models = self.workspace / "environments" / "old-mill" / "models"
        write(models / "build.py", BUILD_MANY)
        result = self.make("environment-build", "ENVIRONMENT=old-mill")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(files(models), ["build.py", "tree.glb", "wheel.glb"])
        arguments = (self.checkout / "uv-arguments").read_text(encoding="utf-8").splitlines()
        self.assertEqual(arguments[:4], ["run", "--no-project", "--python", "3.13"])
        self.assertRegex(arguments[7], r"^bpy==\d+\.\d+\.\d+$")

    def test_an_environment_that_cannot_be_built_is_refused(self) -> None:
        self.refused(
            "ENVIRONMENT is required: run 'make environment-build ENVIRONMENT=<value>'",
            "environment-build",
        )
        for environment in ("../mill", "/etc", "mill/", ".", "-x", "a/b", "mill_1", "mill;id"):
            with self.subTest(environment=environment):
                self.refused(
                    "ENVIRONMENT must be a folder below environments/ such as forest; got "
                    f"{environment}",
                    *("environment-build", f"ENVIRONMENT={environment}"),
                )
        self.refused(
            "../mine/environments/mill/models/build.py is missing",
            *("environment-build", "ENVIRONMENT=mill"),
        )


class CharacterSheetTest(CharacterTargetTest):
    def docker(self, inspected: int) -> Path:
        self.program("docker", DOCKER.format(inspected=inspected))
        return self.checkout / "docker-commands"

    def test_the_sheet_is_drawn_offline_with_only_the_output_folder_writable(self) -> None:
        log = self.docker(0)
        result = self.make(
            *("character-sheet", "CHARACTER=companions/rex"),
            *("OUTPUT=build/sheets/rex.svg", "APP_IMAGE=app:test"),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        inspect, run = log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(inspect, "image inspect app:test")
        self.assertIn(f" --network none --user {os.getuid()}:{os.getgid()} ", run)
        self.assertEqual(
            re.findall(r"--volume (\S+)", run),
            [
                f"{self.characters}:/workspace/characters:ro",
                f"{self.checkout}/build/sheets:/output",
            ],
        )
        self.assertTrue(
            run.endswith(
                "--workdir /workspace --volume "
                f"{self.checkout}/build/sheets:/output app:test character sheet "
                "--characters characters --output /output/rex.svg companions/rex"
            ),
            run,
        )
        self.assertTrue((self.checkout / "build" / "sheets").is_dir())

    def test_the_sheet_of_an_action_is_drawn_from_a_name_or_from_a_file(self) -> None:
        write(self.checkout / "drafts" / "nod.yml", "loop: false\n")
        actions = self.workspace / "actions"
        sheets = f"{self.checkout}/build/sheets:/output"
        for action, mounted, name in (
            ("walk", [], "walk"),
            (
                "drafts/nod.yml",
                [f"{self.checkout}/drafts/nod.yml:/workspace/nod.yml:ro"],
                "nod.yml",
            ),
            ("skip", [f"{actions}:/workspace/actions:ro"], "skip"),
        ):
            with self.subTest(action=action):
                if name == "skip":
                    write(actions / "two-legged" / "skip.yml", "loop: false\n")
                log = self.docker(0)
                log.unlink(missing_ok=True)
                result = self.make(
                    *("action-sheet", "CHARACTER=companions/rex", f"ACTION={action}"),
                    *("OUTPUT=build/sheets/rex.svg", "APP_IMAGE=app:test"),
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                inspect, run = log.read_text(encoding="utf-8").splitlines()
                self.assertEqual(inspect, "image inspect app:test")
                self.assertIn(f" --network none --user {os.getuid()}:{os.getgid()} ", run)
                self.assertEqual(
                    re.findall(r"--volume (\S+)", run),
                    [f"{self.characters}:/workspace/characters:ro", *mounted, sheets],
                )
                self.assertTrue(
                    run.endswith(
                        f" {sheets} app:test action sheet --workspace . --characters characters "
                        f"--character companions/rex --output /output/rex.svg {name}"
                    ),
                    run,
                )

    def test_a_missing_action_file_is_named_and_not_created(self) -> None:
        self.docker(0)
        self.refused(
            "drafts/nod.yml is missing",
            *("action-sheet", "CHARACTER=max", "ACTION=drafts/nod.yml", "OUTPUT=build/max.svg"),
        )
        self.assertFalse((self.checkout / "drafts").exists())

    def test_a_missing_image_names_the_build_target(self) -> None:
        self.docker(1)
        for target in ("character-sheet", "action-sheet"):
            with self.subTest(target=target):
                self.refused(
                    "app:test is missing: run 'make build'",
                    *(target, "CHARACTER=max", "ACTION=walk", "OUTPUT=build/max.svg"),
                    "APP_IMAGE=app:test",
                )


class CharacterArchiveTest(CharacterTargetTest):
    archive: Path

    def setUp(self) -> None:
        super().setUp()
        self.archive = self.workspace.parent / "disk" / "max.tar.gz"
        self.archive.parent.mkdir()

    def character(self, character: str) -> Path:
        directory = self.characters / character
        write(directory / ".notes" / "traits.txt", "Tall.\n")
        script = write(directory / "model" / "build.py", "MODEL = 1\n")
        script.chmod(0o750)
        write(directory / "v1" / "manifest.yml", "version: 1\n").chmod(0o444)
        (directory / "photos").mkdir(mode=0o700)
        (directory / "model" / "character.glb").write_bytes(bytes(range(256)))
        os.utime(script, (1_700_000_000, 1_700_000_000))
        return directory

    def pack(self, character: str = "max") -> dict[str, tuple[int, int, bytes]]:
        directory = self.character(character)
        packed = tree(directory)
        result = self.make("character-pack", f"CHARACTER={character}", f"ARCHIVE={self.archive}")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(tree(directory), packed)
        shutil.rmtree(directory)
        return packed

    def unpack_refused(self, message: str, character: str = "max") -> None:
        before = tree(self.workspace)
        self.refused(
            message, "character-unpack", f"CHARACTER={character}", f"ARCHIVE={self.archive}"
        )
        self.assertEqual(tree(self.workspace), before)

    def test_an_unpacked_folder_equals_the_packed_one(self) -> None:
        for character in ("max", "companions/rex"):
            for empty in (True, False):
                with self.subTest(character=character, empty=empty):
                    self.archive.unlink(missing_ok=True)
                    packed = self.pack(character)
                    if empty:
                        (self.characters / character / "photos").mkdir(parents=True)
                    result = self.make(
                        "character-unpack", f"CHARACTER={character}", f"ARCHIVE={self.archive}"
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(tree(self.characters / character), packed)
                    self.assertEqual(
                        sorted(path.name for path in self.workspace.iterdir()),
                        ["characters", "workspace.yml"],
                    )
                    shutil.rmtree(self.characters)

    def test_the_suffix_of_the_archive_chooses_the_compression(self) -> None:
        for name, start in (("max.tar", b"max/"), ("max.tar.gz", GZIP), ("max.tgz", GZIP)):
            with self.subTest(name=name):
                self.archive = self.archive.with_name(name)
                self.pack()
                self.assertTrue(self.archive.read_bytes().startswith(start))

    def test_an_archive_path_may_hold_spaces_and_colons(self) -> None:
        self.archive = self.archive.with_name("Backup 12:30.tar.gz")
        packed = self.pack()
        result = self.make("character-unpack", "CHARACTER=max", f"ARCHIVE={self.archive}")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(tree(self.characters / "max"), packed)

    def test_an_existing_archive_is_never_overwritten(self) -> None:
        self.character("max")
        self.archive.write_bytes(b"an older backup")
        self.refused(
            f"{self.archive} exists already: name another file or remove it first",
            *("character-pack", "CHARACTER=max", f"ARCHIVE={self.archive}"),
        )
        self.assertEqual(self.archive.read_bytes(), b"an older backup")

    def test_an_archive_that_git_could_commit_is_refused(self) -> None:
        self.character("max")
        subprocess.run(["git", "init", "--quiet"], cwd=self.checkout, check=True)
        write(self.checkout / ".gitignore", "/build/\n")
        for archive in ("max.tar.gz", "cache/../max.tar.gz", str(self.checkout / "max.tar")):
            with self.subTest(archive=archive):
                self.refused(
                    f"{archive} lies in the repository, where git could commit it",
                    *("character-pack", "CHARACTER=max", f"ARCHIVE={archive}"),
                )
                self.assertEqual(list(self.checkout.glob("*.tar*")), [])
        (self.checkout / "build").mkdir(exist_ok=True)
        ignored = self.make("character-pack", "CHARACTER=max", "ARCHIVE=build/max.tar.gz")
        self.assertEqual(ignored.returncode, 0, ignored.stderr)

    def test_a_folder_without_files_of_its_own_is_not_packed(self) -> None:
        (self.characters / "max" / "photos").mkdir(parents=True)
        for character in ("max", "nobody"):
            with self.subTest(character=character):
                self.refused(
                    f"../mine/characters/{character}/ holds no files to pack",
                    *("character-pack", f"CHARACTER={character}", f"ARCHIVE={self.archive}"),
                )
                self.assertFalse(self.archive.exists())

    def test_a_failed_pack_leaves_no_archive_behind(self) -> None:
        unreadable = self.character("max") / "model" / "character.glb"
        unreadable.chmod(0)
        self.refused("character.glb", "character-pack", "CHARACTER=max", f"ARCHIVE={self.archive}")
        self.assertFalse(self.archive.exists())

    def test_a_folder_that_holds_files_is_not_unpacked_over(self) -> None:
        self.pack()
        for name in ("photo.jpg", "model/.hidden"):
            with self.subTest(name=name):
                write(self.characters / "max" / name, "mine")
                self.unpack_refused(
                    "../mine/characters/max/ holds files already, such as "
                    f"../mine/characters/max/{name}: move them away first"
                )
                shutil.rmtree(self.characters / "max")

    def test_an_archive_without_the_character_changes_nothing(self) -> None:
        self.pack()
        self.unpack_refused(
            f"{self.archive} is damaged or holds no character ann: nothing was unpacked", "ann"
        )

    def test_a_damaged_archive_changes_nothing(self) -> None:
        self.pack()
        data = self.archive.read_bytes()
        self.archive.write_bytes(data[: len(data) // 2])
        self.unpack_refused(
            f"{self.archive} is damaged or holds no character max: nothing was unpacked"
        )

    def test_a_missing_archive_is_named(self) -> None:
        self.unpack_refused(f"{self.archive} is missing")


class FrozenVersionTest(CharacterTargetTest):
    def freeze(self, versions: Iterable[str]) -> None:
        for version in versions:
            write(self.characters / version / "manifest.yml", f"version: {version}\n")
            write(self.characters / version / "layers" / "head.svg", "<svg/>\n")

    def render(self) -> Path:
        self.program("docker", WORKER)
        self.program("animonio", RENDERER)
        write(self.workspace / "projects" / "tour" / "project.yml", "scenes: []\n")
        write(self.workspace / "projects" / "tour" / "assets" / "hill.svg", "<svg/>\n")
        for name in ("projects/other/project.yml", "recordings/voice.wav", "ideas/nod.yml"):
            write(self.workspace / name, "private")
        own = {name for name in OWN if (self.workspace / name).is_dir()}
        stack, before = self.workspace.parent / "stack", tree(self.workspace)
        result = self.make(
            *("render", "PROJECT=tour", f"RENDER_ROOT={stack}"),
            "CONTROLLER_IMAGE=controller:test",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        video = self.workspace / "videos" / "tour.mp4"
        self.assertEqual(video.read_text(encoding="utf-8"), "video")
        after = tree(self.workspace)
        self.assertEqual({name for name in after if name not in before}, {"videos", MADE})
        self.assertEqual({name: after[name] for name in before}, before)
        copied = stack / "input" / "tour"
        self.assertEqual(files(copied / "project"), ["assets/hill.svg", "project.yml"])
        self.assertEqual(
            {path.name for path in copied.iterdir()},
            {"project", "characters", "environments", *own},
        )
        options = (self.checkout / "animonio-arguments").read_text(encoding="utf-8").splitlines()
        self.assertEqual(options[options.index("--workspace") + 1], str(copied))
        return copied / "characters"

    def test_render_copies_the_own_files_that_there_are(self) -> None:
        for name in ("actions/two-legged/skip.yml", "situations/four-legged/shy.yml"):
            write(self.workspace / name, name)
        copied = self.render().parent
        self.assertEqual(files(copied / "actions"), ["two-legged/skip.yml"])
        self.assertEqual(files(copied / "situations"), ["four-legged/shy.yml"])

    def test_render_copies_only_the_frozen_versions_of_environments(self) -> None:
        environments = self.workspace / "environments"
        for version in ("mill/v1", "mill/v12"):
            write(environments / version / "manifest.yml", f"version: {version}\n")
            write(environments / version / "models" / "tree.glb", "tree")
        for name in ("mill/environment.yml", "mill/models/build.py", "mill/v0/manifest.yml"):
            write(environments / name, "draft")
        copied = self.render()
        self.assertEqual(files(copied), [])
        self.assertEqual(
            files(copied.parent / "environments"),
            [
                *("mill/v1/manifest.yml", "mill/v1/models/tree.glb"),
                *("mill/v12/manifest.yml", "mill/v12/models/tree.glb"),
            ],
        )

    def test_render_copies_only_the_frozen_versions_into_the_stack(self) -> None:
        self.freeze(FROZEN)
        for name in UNFROZEN:
            write(self.characters / name, "private")
        copied = self.render()
        self.assertEqual(
            files(copied),
            sorted(
                f"{version}/{name}"
                for version in FROZEN
                for name in ("manifest.yml", "layers/head.svg")
            ),
        )

    def test_render_works_without_a_frozen_character(self) -> None:
        write(self.characters / "max" / "photo.jpg", "private")
        self.assertEqual(files(self.render()), [])

    def test_render_works_without_a_characters_folder(self) -> None:
        self.assertEqual(files(self.render()), [])

    def deploy(self, target: str, given: str) -> subprocess.CompletedProcess[str]:
        return self.make(
            *("--dry-run", target, given, "TAGS=docker"),
            *("INVENTORY=production", "VAULT_PASSWORD_FILE=/run/vault-password"),
            *("SSH_AUTH_SOCK=/run/agent.sock", "CONTROLLER_IMAGE=controller:test"),
        )

    def test_deploy_hands_the_playbook_only_what_a_render_needs(self) -> None:
        self.freeze(FROZEN)
        for name in UNFROZEN:
            write(self.characters / name, "private")
        for name in ("v1/manifest.yml", "v12/manifest.yml", "models/build.py"):
            write(self.workspace / "environments" / "mill" / name, "mill")
        write(self.workspace / "projects" / "tour" / "project.yml", "scenes: []\n")
        for target, given, folders in (
            (
                "character-deploy",
                "CHARACTER=max",
                ["characters/max/v1", "characters/max/v2", "characters/max/v10"],
            ),
            (
                "character-deploy",
                "CHARACTER=companions/rex",
                ["characters/companions/rex/v1"],
            ),
            (
                "environment-deploy",
                "ENVIRONMENT=mill",
                ["environments/mill/v1", "environments/mill/v12"],
            ),
            ("project-deploy", "PROJECT=tour", ["projects/tour"]),
            ("project-deploy", "PROJECT=tour", ["projects/tour", *OWN]),
        ):
            with self.subTest(target=target, folders=folders):
                if folders[1:] == list(OWN):
                    for name in OWN:
                        write(self.workspace / name / "two-legged" / "skip.yml", "own")
                result = self.deploy(target, given)
                self.assertEqual(result.returncode, 0, result.stderr)
                commands = result.stdout.replace("\\\n\t", "").splitlines()
                check, playbook = (line for line in commands if line.startswith("docker run "))
                self.assertIn("--entrypoint ansible-inventory controller:test", check)
                self.assertIn(f"--volume {self.checkout}:/workspace:ro ", playbook)
                self.assertIn(f"--volume {self.workspace}:/srv/workspace:ro ", playbook)
                self.assertIn("--volume /run/agent.sock:/run/ssh-agent.sock ", playbook)
                extra_vars = json.dumps(
                    {"animonio_workspace": "/srv/workspace", "animonio_workspace_folders": folders}
                )
                self.assertTrue(
                    playbook.endswith(
                        "--entrypoint ansible-playbook controller:test "
                        "--inventory /srv/workspace/inventories/production "
                        f"--extra-vars '{extra_vars}' playbooks/workspace.yml"
                    ),
                    playbook,
                )

    def test_deploy_refuses_what_has_no_frozen_version_or_project_file(self) -> None:
        for name in UNFROZEN:
            write(self.characters / name, "private")
        character = "holds no frozen version: run 'animonio character freeze' first"
        environment = "holds no frozen version: run 'animonio environment freeze' first"
        for target, given, message in (
            ("character-deploy", "CHARACTER=max", f"characters/max/ {character}"),
            ("character-deploy", "CHARACTER=nobody", f"characters/nobody/ {character}"),
            ("environment-deploy", "ENVIRONMENT=mill", f"environments/mill/ {environment}"),
            ("project-deploy", "PROJECT=tour", "projects/tour/project.yml is missing"),
        ):
            with self.subTest(target=target, given=given):
                result = self.deploy(target, given)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(f"../mine/{message}", result.stderr)
                self.assertEqual(result.stdout, "")
