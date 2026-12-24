import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any, ClassVar

import yaml

from tests.image.containers import image
from tests.image.test_controller_ansible import ROLE_TASKS_PLAYBOOK
from tests.repository import ROOT, cache_arguments
from tests.unit.character.samples.kit import write_style

ROLE_VARS = yaml.safe_load((ROOT / "roles" / "animonio" / "vars" / "main.yml").read_text())
LLM_IMAGE = ROLE_VARS["animonio_llm_image"]
MODEL = ROLE_VARS["animonio_llm_model"]
MODELS_VOLUME = "animonio-test-llm-models"
READY_SECONDS = 120
SEED = "7"
VOICE = "speech/kokoro/af_heart"
TEXT = "A slim fox with a red bun, a green hoodie, glasses, and a cap."
WAVING = "A cheerful owl in a blue scarf who waves at the viewer."


def docker(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["docker", *arguments], capture_output=True, check=False, text=True)


def checked(*arguments: str) -> str:
    result = docker(*arguments)
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout[-4000:])
    return result.stdout


def lay_out_the_model_store(workspace: Path) -> None:
    (workspace / "ollama.yml").write_text(
        ROLE_TASKS_PLAYBOOK.format(tasks="ollama"), encoding="utf-8"
    )
    checked(
        *("run", "--rm", "--volume", f"{ROOT}:/workspace:ro"),
        *("--volume", f"{workspace}:/test:ro", "--volume", f"{MODELS_VOLUME}:/models"),
        *cache_arguments(),
        *("--workdir", "/workspace", "--entrypoint", "ansible-playbook"),
        image("ANIMONIO_CONTROLLER_IMAGE"),
        *("--extra-vars", "animonio_llm_models_directory=/models", "/test/ollama.yml"),
    )


class LlmImageTest(unittest.TestCase):
    name: ClassVar[str]
    work: ClassVar[Path]
    shown: ClassVar[subprocess.CompletedProcess[str]]
    first: ClassVar[subprocess.CompletedProcess[str]]
    first_suggestion: ClassVar[str]
    second: ClassVar[subprocess.CompletedProcess[str]]
    second_suggestion: ClassVar[str]
    accepted: ClassVar[subprocess.CompletedProcess[str]]
    built: ClassVar[subprocess.CompletedProcess[str]]
    briefed: ClassVar[subprocess.CompletedProcess[str]]
    brief: ClassVar[dict[str, Any]]

    @classmethod
    def wait_until_ready(cls) -> None:
        deadline = time.monotonic() + READY_SECONDS
        while docker("exec", cls.name, "ollama", "show", MODEL).returncode != 0:
            if time.monotonic() > deadline:
                logs = docker("logs", cls.name)
                message = f"Ollama did not serve {MODEL} within {READY_SECONDS} s: {logs.stderr}"
                raise AssertionError(message[-4000:])
            time.sleep(1)

    @classmethod
    def character(cls, action: str, *arguments: str) -> subprocess.CompletedProcess[str]:
        return docker(
            *("run", "--rm", "--network", cls.name, "--user", f"{os.getuid()}:{os.getgid()}"),
            *("--volume", f"{cls.work}:{cls.work}", image("ANIMONIO_APP_IMAGE")),
            *("character", action, "--characters", str(cls.work / "characters"), *arguments),
        )

    @classmethod
    def describe(cls, *arguments: str) -> subprocess.CompletedProcess[str]:
        return cls.character(
            "describe",
            *("--engines", str(cls.work / "engines.yml"), "--seed", SEED, "--voice", VOICE),
            *arguments,
        )

    @classmethod
    def suggestion(cls, character_id: str) -> str:
        return (cls.work / "characters" / character_id / "suggestion.yml").read_text(
            encoding="utf-8"
        )

    @classmethod
    def setUpClass(cls) -> None:
        workspace = tempfile.TemporaryDirectory()
        cls.addClassCleanup(workspace.cleanup)
        cls.work = Path(workspace.name)
        cls.name = f"animonio-llm-test-{os.getpid()}"
        parts = cls.work / "parts"
        write_style(parts, "flat")
        engines = {
            "engines": {
                "speech": {"url": "http://speech:8000", "timeout": 5, "models": {"k": "k"}}
            },
            "assistant": {
                "url": "http://llm:11434",
                "model": MODEL,
                "timeout": ROLE_VARS["animonio_llm_timeout"],
                "retries": ROLE_VARS["animonio_llm_retries"],
            },
        }
        (cls.work / "engines.yml").write_text(yaml.safe_dump(engines), encoding="utf-8")
        lay_out_the_model_store(cls.work)
        checked("network", "create", "--internal", cls.name)
        cls.addClassCleanup(docker, "network", "rm", cls.name)
        checked(
            *("run", "--detach", "--name", cls.name, "--network", cls.name),
            *("--network-alias", "llm", "--user", "10001:10001"),
            *("--env", "OLLAMA_MODELS=/models", "--env", "HOME=/tmp", "--env", "OLLAMA_NOPRUNE=1"),
            *("--volume", f"{MODELS_VOLUME}:/models", LLM_IMAGE),
        )
        cls.addClassCleanup(docker, "rm", "--force", cls.name)
        cls.wait_until_ready()
        cls.shown = docker("exec", cls.name, "ollama", "show", MODEL)
        recipe = ("--kind", "recipe", "--parts", str(parts), "red-fox", TEXT)
        cls.first = cls.describe(*recipe)
        cls.first_suggestion = cls.suggestion("red-fox")
        cls.second = cls.describe(*recipe)
        cls.second_suggestion = cls.suggestion("red-fox")
        cls.accepted = cls.character("accept", "red-fox")
        cls.built = cls.character("build", "--parts", str(parts), "red-fox")
        cls.briefed = cls.describe(
            *("--kind", "generation", "--canvas", "512x512", "--candidates", "2"),
            *("blue-owl", WAVING),
        )
        cls.character("accept", "blue-owl")
        cls.brief = yaml.safe_load(
            (cls.work / "characters" / "blue-owl" / "generation.yml").read_text(encoding="utf-8")
        )

    def test_the_store_that_the_role_lays_out_serves_the_pinned_model(self) -> None:
        self.assertEqual(self.shown.returncode, 0, self.shown.stderr)
        self.assertIn("Apache License", self.shown.stdout)

    def test_a_described_recipe_names_only_parts_of_the_library_and_builds(self) -> None:
        self.assertEqual(self.first.returncode, 0, self.first.stderr)
        self.assertEqual(self.accepted.returncode, 0, self.accepted.stderr)
        self.assertEqual(self.built.returncode, 0, self.built.stderr)
        suggestion = yaml.safe_load(self.first_suggestion)
        self.assertEqual((suggestion["kind"], suggestion["model"]), ("recipe", MODEL))
        self.assertEqual(suggestion["recipe"]["text"], TEXT)

    def test_the_same_text_seed_and_model_give_the_same_suggestion(self) -> None:
        self.assertEqual(self.second.returncode, 0, self.second.stderr)
        self.assertEqual(self.second_suggestion, self.first_suggestion)

    def test_a_described_brief_holds_prompts_and_the_owners_words(self) -> None:
        self.assertEqual(self.briefed.returncode, 0, self.briefed.stderr)
        self.assertEqual(self.brief["text"], WAVING)
        self.assertEqual(
            (self.brief["canvas"], self.brief["candidates"]), ({"width": 512, "height": 512}, 2)
        )
        self.assertTrue(self.brief["description"].strip())
        self.assertTrue(self.brief["style"].strip())
