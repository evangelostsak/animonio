import json
import re
import unittest
from pathlib import Path, PurePosixPath
from typing import Any

import jinja2
import yaml

from animonio.spec.engines import Engines
from tests.repository import ROOT, cache_hosts

CONTROLLER_STACK = (
    ROOT / "compose.yml",
    ROOT / "compose-gpu.yml",
    ROOT / "cache" / "controller.yml",
)
CACHE_COMPOSE = ROOT / "cache" / "compose.yml"
ROLE = ROOT / "roles" / "animonio"
ENV_EXAMPLE = ROOT / ".env.example"
MAKEFILE = ROOT / "Makefile"
SUBSTITUTION = re.compile(r"\$(?:\$|\{(?P<braced>[^}]*)\}|(?P<bare>[A-Za-z_][A-Za-z0-9_]*))")
REQUIRED = re.compile(r"^(?P<name>[A-Za-z_][A-Za-z0-9_]*):\?\S.*$")
ASSIGNMENT = re.compile(r"^(?P<name>[A-Za-z_][A-Za-z0-9_]*)=", re.MULTILINE)


def substitutions(path: Path) -> list[re.Match[str]]:
    return [
        match
        for match in SUBSTITUTION.finditer(path.read_text(encoding="utf-8"))
        if match["braced"] is not None or match["bare"] is not None
    ]


def compose(path: Path) -> dict[str, Any]:
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        message = f"{path} is not a YAML mapping"
        raise TypeError(message)
    return document


class ComposeVariableTest(unittest.TestCase):
    def test_every_variable_is_required_with_a_message(self) -> None:
        for path in (*CONTROLLER_STACK, CACHE_COMPOSE):
            with self.subTest(path=path.relative_to(ROOT).as_posix()):
                loose = [
                    match.group(0)
                    for match in substitutions(path)
                    if match["braced"] is None or not REQUIRED.match(match["braced"])
                ]
                self.assertEqual(loose, [])

    def test_env_example_documents_exactly_the_variables_the_controller_stack_reads(self) -> None:
        read = {
            required["name"]
            for path in CONTROLLER_STACK
            for match in substitutions(path)
            if match["braced"] is not None and (required := REQUIRED.match(match["braced"]))
        }
        documented = set(ASSIGNMENT.findall(ENV_EXAMPLE.read_text(encoding="utf-8")))
        self.assertEqual(sorted(documented), sorted(read))


class WorkerTest(unittest.TestCase):
    def test_the_worker_reads_the_folders_the_role_fills_without_writing_to_them(self) -> None:
        template = (ROLE / "templates" / "compose.yml.j2").read_text(encoding="utf-8")
        variables = yaml.safe_load((ROLE / "vars" / "main.yml").read_text(encoding="utf-8"))
        environment = jinja2.Environment(undefined=jinja2.StrictUndefined)  # noqa: S701
        stack = yaml.safe_load(
            environment.from_string(template).render(
                variables,
                animonio_gpu=False,
                animonio_llm_enabled=False,
                animonio_download_cache={},
            )
        )
        mounts = [volume.split(":") for volume in stack["services"]["worker"]["volumes"]]
        folders = [mount for mount in mounts if mount[0].startswith("./")]
        directories = ("animonio_config_directory", "animonio_characters_directory")
        self.assertEqual(
            [source for source, _, _ in folders],
            [f"./{PurePosixPath(variables[name]).name}" for name in directories],
        )
        self.assertEqual({mode for _, _, mode in folders}, {"ro"})


class DownloadCacheTest(unittest.TestCase):
    def test_the_cached_hosts_are_listed_once_in_order(self) -> None:
        self.assertEqual(cache_hosts(), sorted(set(cache_hosts())))

    def test_the_controller_resolves_exactly_the_cached_hosts_to_the_cache(self) -> None:
        controller = compose(ROOT / "cache" / "controller.yml")["services"]["controller"]
        self.assertEqual(sorted(controller["extra_hosts"]), cache_hosts())
        self.assertEqual(controller["network_mode"], "bridge")

    def test_the_cache_publishes_no_port_and_joins_only_the_default_bridge(self) -> None:
        cache = compose(CACHE_COMPOSE)["services"]["cache"]
        self.assertNotIn("ports", cache)
        self.assertNotIn("networks", cache)
        self.assertEqual(cache["network_mode"], "bridge")

    def test_the_store_is_a_named_volume_that_no_other_project_declares(self) -> None:
        self.assertEqual(compose(CACHE_COMPOSE)["volumes"], {"store": {"name": "animonio-cache"}})
        for path in CONTROLLER_STACK:
            with self.subTest(path=path.relative_to(ROOT).as_posix()):
                self.assertNotIn("animonio-cache", path.read_text(encoding="utf-8"))

    def test_the_comfyui_build_reads_its_secret_from_inside_the_stack_directory(self) -> None:
        template = (ROLE / "templates" / "compose.yml.j2").read_text(encoding="utf-8")
        variables = yaml.safe_load((ROLE / "vars" / "main.yml").read_text(encoding="utf-8"))
        environment = jinja2.Environment(undefined=jinja2.ChainableUndefined)  # noqa: S701
        stack = yaml.safe_load(
            environment.from_string(template).render(
                animonio_gpu=True,
                animonio_llm_enabled=False,
                animonio_download_cache={"address": "172.17.0.2", "hosts": cache_hosts()},
                animonio_system_certificates=variables["animonio_system_certificates"],
                animonio_cache_certificates=variables["animonio_cache_certificates"],
            )
        )
        self.assertEqual(stack["services"]["comfyui"]["build"]["secrets"], ["animonio-cache"])
        self.assertEqual(sorted(stack["secrets"]), ["animonio-cache"])
        path = PurePosixPath(stack["secrets"]["animonio-cache"]["file"])
        self.assertFalse(path.is_absolute())
        self.assertNotIn("..", path.parts)

    def test_the_worker_engines_file_carries_the_cubism_switch(self) -> None:
        template = (ROLE / "templates" / "engines.yml.j2").read_text(encoding="utf-8")
        variables = yaml.safe_load((ROLE / "vars" / "main.yml").read_text(encoding="utf-8"))
        environment = jinja2.Environment(undefined=jinja2.StrictUndefined)  # noqa: S701
        environment.filters["to_json"] = json.dumps
        for enabled in (True, False):
            rendered = environment.from_string(template).render(
                variables,
                animonio_gpu=False,
                animonio_llm_enabled=False,
                animonio_cubism_enabled=enabled,
            )
            with self.subTest(enabled=enabled):
                self.assertIs(Engines.model_validate(yaml.safe_load(rendered)).cubism, enabled)

    def test_the_cache_image_is_pinned_by_digest(self) -> None:
        self.assertRegex(
            MAKEFILE.read_text(encoding="utf-8"),
            r"(?m)^CACHE_IMAGE := nginx:[\w.-]+@sha256:[0-9a-f]{64}$",
        )
