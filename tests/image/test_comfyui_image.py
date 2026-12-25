import hashlib
import json
import os
import shutil
import struct
import subprocess
import tempfile
import time
import unittest
import zlib
from pathlib import Path
from typing import Any, ClassVar

import yaml

from animonio.character.images import read_png
from animonio.environment.frozen import freeze
from animonio.environment.load import load_world
from tests.image.containers import image
from tests.repository import ROOT, cache_arguments
from tests.unit.character.samples.drawings import png_chunk
from tests.unit.environment.worlds import write_world

MANIFEST = yaml.safe_load((ROOT / "roles" / "animonio" / "vars" / "models.yml").read_text())
(BIREFNET,) = MANIFEST["animonio_comfyui_manifest"]["birefnet"]["files"]
MODELS_VOLUME = "animonio-test-comfyui-models"
MODEL = f"/models/{BIREFNET['directory']}/{BIREFNET['name']}"
WORKFLOWS = "/usr/share/animonio/workflows"
STATS = "http://127.0.0.1:8188/system_stats"
READY_SECONDS = 300
WIDTH, HEIGHT = 96, 64
SEED = "7"


def docker(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["docker", *arguments], capture_output=True, check=False, text=True)


def checked(*arguments: str) -> str:
    result = docker(*arguments)
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return result.stdout


def picture(width: int, height: int) -> bytes:
    def pixel(x: int, y: int) -> bytes:
        inside = width // 4 <= x < 3 * width // 4 and height // 4 <= y < 3 * height // 4
        return b"\xd0\x30\x30" if inside else b"\xff\xff\xff"

    rows = b"".join(b"\0" + b"".join(pixel(x, y) for x in range(width)) for y in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"".join(
        (
            b"\x89PNG\r\n\x1a\n",
            png_chunk(b"IHDR", header),
            png_chunk(b"IDAT", zlib.compress(rows)),
            png_chunk(b"IEND", b""),
        )
    )


def fetch_model() -> None:
    sum_line = f"{BIREFNET['sha256']}  {MODEL}"
    checked(
        *(
            "run",
            "--rm",
            "--user",
            "0:0",
            "--volume",
            f"{MODELS_VOLUME}:/models",
            *cache_arguments(),
        ),
        *("--entrypoint", "sh", image("ANIMONIO_COMFYUI_IMAGE"), "-c"),
        f'echo "{sum_line}" | sha256sum --check --status || {{ '
        f"mkdir -p {Path(MODEL).parent} && curl --fail --silent --show-error --location "
        f'--output {MODEL} {BIREFNET["url"]} && echo "{sum_line}" | sha256sum --check; }}',
    )


class ComfyUIImageTest(unittest.TestCase):
    name: ClassVar[str]
    work: ClassVar[Path]
    stats: ClassVar[dict[str, Any]]
    object_info: ClassVar[dict[str, Any]]
    egress: ClassVar[subprocess.CompletedProcess[str]]
    ports: ClassVar[str]
    first: ClassVar[subprocess.CompletedProcess[str]]
    second: ClassVar[subprocess.CompletedProcess[str]]
    broken: ClassVar[subprocess.CompletedProcess[str]]

    @classmethod
    def wait_until_ready(cls) -> None:
        deadline = time.monotonic() + READY_SECONDS
        while docker("exec", cls.name, "curl", "--fail", "--silent", STATS).returncode != 0:
            if time.monotonic() > deadline:
                logs = docker("logs", cls.name)
                message = f"ComfyUI did not answer within {READY_SECONDS} s: {logs.stderr[-4000:]}"
                raise AssertionError(message)
            time.sleep(1)

    @classmethod
    def generate(cls, picture_name: str, output: str) -> subprocess.CompletedProcess[str]:
        return docker(
            *("run", "--rm", "--network", cls.name, "--user", f"{os.getuid()}:{os.getgid()}"),
            *("--volume", f"{cls.work}:{cls.work}", image("ANIMONIO_APP_IMAGE"), "generate"),
            *("--engines", str(cls.work / "engines.yml")),
            *("--workflow", f"{WORKFLOWS}/remove-background.yml", "--seed", SEED),
            *("--input", f"image={cls.work / picture_name}", "--output", str(cls.work / output)),
        )

    @classmethod
    def setUpClass(cls) -> None:
        workspace = tempfile.TemporaryDirectory()
        cls.addClassCleanup(workspace.cleanup)
        cls.work = Path(workspace.name)
        cls.name = f"animonio-comfyui-test-{os.getpid()}"
        (cls.work / "subject.png").write_bytes(picture(WIDTH, HEIGHT))
        (cls.work / "broken.png").write_bytes(b"not a picture")
        engines = {
            "engines": {
                "speech": {"url": "http://speech:8000", "timeout": 5, "models": {"k": "k"}}
            },
            "generation": {"url": "http://comfyui:8188", "timeout": 900},
        }
        (cls.work / "engines.yml").write_text(yaml.safe_dump(engines), encoding="utf-8")
        fetch_model()
        checked("network", "create", "--internal", cls.name)
        cls.addClassCleanup(docker, "network", "rm", cls.name)
        checked(
            *("run", "--detach", "--name", cls.name, "--network", cls.name),
            *("--network-alias", "comfyui", "--volume", f"{MODELS_VOLUME}:/opt/comfyui/models:ro"),
            *(image("ANIMONIO_COMFYUI_IMAGE"), "--cpu"),
        )
        cls.addClassCleanup(docker, "rm", "--force", cls.name)
        cls.wait_until_ready()
        cls.stats = json.loads(checked("exec", cls.name, "curl", "--fail", "--silent", STATS))
        cls.object_info = json.loads(
            checked(
                "exec", cls.name, "curl", "--fail", "--silent", "http://127.0.0.1:8188/object_info"
            )
        )
        cls.egress = docker(
            "exec", cls.name, "curl", "--silent", "--max-time", "5", "https://huggingface.co"
        )
        cls.ports = checked("port", cls.name)
        cls.first = cls.generate("subject.png", "first")
        checked("restart", cls.name)
        cls.wait_until_ready()
        cls.second = cls.generate("subject.png", "second")
        cls.broken = cls.generate("broken.png", "broken")

    def test_the_pinned_comfyui_runs_with_the_pinned_torch(self) -> None:
        system = self.stats["system"]
        self.assertEqual(system["comfyui_version"], "0.45.0")
        self.assertEqual(system["pytorch_version"], "2.14.1+cpu")

    def test_comfyui_publishes_no_port_and_reaches_no_other_network(self) -> None:
        self.assertEqual(self.ports, "")
        self.assertNotEqual(self.egress.returncode, 0)

    def test_every_committed_workflow_uses_nodes_and_inputs_of_the_pinned_commit(self) -> None:
        for path in sorted((ROOT / "workflows").rglob("*.json")):
            graph = json.loads(path.read_text(encoding="utf-8"))
            for node, entry in graph.items():
                with self.subTest(workflow=path.relative_to(ROOT).as_posix(), node=node):
                    self.assertIn(entry["class_type"], self.object_info)
                    known = self.object_info[entry["class_type"]]["input"]
                    declared = {**known["required"], **known.get("optional", {})}
                    self.assertEqual(sorted(set(entry["inputs"]) - set(declared)), [])

    def test_the_background_of_an_image_becomes_transparent(self) -> None:
        self.assertEqual(self.first.returncode, 0, self.first.stderr[-4000:])
        cutout = self.work / "first" / "image-1.png"
        self.assertEqual(self.first.stdout, f"{cutout}: image with seed {SEED}\n")
        found = read_png(cutout.read_bytes())
        self.assertEqual((found.width, found.height, found.alpha), (WIDTH, HEIGHT, True))
        workflow = f"{WORKFLOWS}/remove-background.yml"
        self.assertIn(f"{workflow}: node 3 (RemoveBackground): started\n", self.first.stderr)
        self.assertIn(f"{workflow}: node 6 (SaveImage): started\n", self.first.stderr)

    def test_the_same_workflow_inputs_and_seed_give_the_same_image_after_a_restart(self) -> None:
        self.assertEqual(self.second.returncode, 0, self.second.stderr[-4000:])
        self.assertEqual(
            (self.work / "second" / "image-1.png").read_bytes(),
            (self.work / "first" / "image-1.png").read_bytes(),
        )

    def test_an_environment_freezes_generated_files_with_what_made_them(self) -> None:
        self.assertEqual(self.first.returncode, 0, self.first.stderr[-4000:])
        generated = self.work / "first"
        directory = write_world(self.work / "environments", "meadow")
        (directory / "pictures" / "sign.svg").unlink()
        shutil.copyfile(generated / "image-1.png", directory / "pictures" / "sign.png")
        shutil.copyfile(generated / "made.yml", directory / "pictures" / "sign.yml")
        shutil.rmtree(directory / "clips" / "mill")
        shutil.copytree(generated, directory / "clips" / "mill")
        frozen = freeze(load_world(self.work / "environments", "meadow"))
        manifest = yaml.safe_load((frozen / "manifest.yml").read_text(encoding="utf-8"))
        graph = (ROOT / "workflows" / "remove-background.json").read_bytes()
        for record, image_file in (
            ("pictures/sign.yml", "pictures/sign.png"),
            ("clips/mill/made.yml", "clips/mill/image-1.png"),
        ):
            with self.subTest(record=record):
                made = manifest["made"][record]["generated"]
                self.assertEqual(
                    {name: made[name] for name in ("workflow", "sha256", "models", "seed")},
                    {
                        "workflow": "remove-background.yml",
                        "sha256": hashlib.sha256(graph).hexdigest(),
                        "models": {BIREFNET["name"]: BIREFNET["sha256"]},
                        "seed": int(SEED),
                    },
                )
                self.assertEqual(
                    (frozen / image_file).read_bytes(), (generated / "image-1.png").read_bytes()
                )

    def test_a_failing_node_fails_the_job_with_comfyuis_error_message(self) -> None:
        self.assertEqual((self.broken.returncode, self.broken.stdout), (1, ""))
        self.assertIn(
            f"{WORKFLOWS}/remove-background.yml: node 1 (LoadImage) failed: ", self.broken.stderr
        )
        self.assertIn("cannot identify image file", self.broken.stderr)
