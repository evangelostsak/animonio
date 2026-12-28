import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from tests.image.containers import image
from tests.repository import ROOT, cache_arguments, recap

INVENTORY = """animonio_servers:
  hosts:
    controller:
      ansible_connection: local
      ansible_become: false
      ansible_python_interpreter: /opt/venv/bin/python
      docker_version: "29.9.2"
      docker_compose_version: "5.6.1"
      docker_log_max_size: 10m
      animonio_image_repository: animonio/app
      animonio_image_source: load
      animonio_image_archive: /workspace/build/images/app.tar
      animonio_comfyui_models: []
      animonio_llm_enabled: false
      animonio_cubism_enabled: false
"""
ROLE_TASKS_PLAYBOOK = """- name: Run tasks of the animonio role
  hosts: localhost
  connection: local
  gather_facts: false
  tasks:
    - name: Run the {tasks} tasks
      ansible.builtin.include_role:
        name: animonio
        tasks_from: {tasks}
"""


def make(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["make", "--no-print-directory", *arguments],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )


def new_inventory(workspace: Path) -> Path:
    (workspace / "workspace.yml").write_text("format: 1\n", encoding="utf-8")
    inventory = workspace / "inventories" / "test"
    inventory.mkdir(parents=True)
    return inventory


def local_playbook(tags: str, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--volume",
            f"{ROOT}:/workspace:ro",
            "--workdir",
            "/workspace",
            "--entrypoint",
            "ansible-playbook",
            image("ANIMONIO_CONTROLLER_IMAGE"),
            "--inventory",
            "inventories/local",
            "--tags",
            tags,
            *arguments,
            "playbooks/site.yml",
        ],
        capture_output=True,
        check=False,
        text=True,
    )


def local_stack(*arguments: str) -> subprocess.CompletedProcess[str]:
    return local_playbook(
        "animonio",
        *("--extra-vars", '{"animonio_gpu": false, "animonio_download_cache": {}}'),
        *arguments,
    )


def model_file(directory: str, name: str, digest: str) -> dict[str, str]:
    return {
        "directory": directory,
        "name": name,
        "url": f"file:///test/source/{name}",
        "license": "MIT",
        "sha256": digest,
    }


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class AnimonioRoleVersionTest(unittest.TestCase):
    def test_local_stack_without_a_version_is_refused(self) -> None:
        result = local_stack()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing required arguments: animonio_version", result.stdout)

    def test_local_stack_without_the_gpu_flag_is_refused(self) -> None:
        result = local_playbook(
            "animonio",
            *("--extra-vars", '{"animonio_version": "0.1.0", "animonio_download_cache": {}}'),
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing required arguments: animonio_gpu", result.stdout)

    def test_local_stack_without_the_download_cache_is_refused(self) -> None:
        result = local_playbook(
            "animonio", "--extra-vars", '{"animonio_version": "0.1.0", "animonio_gpu": false}'
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing required arguments: animonio_download_cache", result.stdout)

    def test_latest_version_is_refused(self) -> None:
        result = local_stack("--extra-vars", "animonio_version=latest")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("animonio_version=latest is not a fixed release version", result.stdout)


# Exception: these hosts have no NVIDIA driver, so a role that ran would fail at its first task;
# a clean or later failure therefore proves the role was skipped.
class NvidiaRoleTest(unittest.TestCase):
    def test_host_with_the_gpu_flag_false_is_not_changed(self) -> None:
        result = local_playbook(
            "nvidia",
            "--extra-vars",
            '{"animonio_gpu": false, "animonio_version": "0.1.0", "animonio_download_cache": {}}',
        )
        self.assertEqual(result.returncode, 0, result.stdout[-4000:])
        self.assertEqual(recap(result.stdout)["controller"]["changed"], 0)

    def test_host_without_the_gpu_flag_is_not_changed_before_the_stack_refuses_it(self) -> None:
        result = local_playbook(
            "nvidia",
            *("--extra-vars", '{"animonio_version": "0.1.0", "animonio_download_cache": {}}'),
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing required arguments: animonio_gpu", result.stdout)
        self.assertNotIn("nvidia-smi finds no working NVIDIA driver", result.stdout)
        self.assertEqual(recap(result.stdout)["controller"]["changed"], 0)

    def test_gpu_host_without_a_driver_fails_before_any_change(self) -> None:
        result = local_playbook("nvidia", "--extra-vars", '{"animonio_gpu": true}')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(
            "controller sets animonio_gpu to true, but nvidia-smi finds no working NVIDIA driver",
            result.stdout,
        )
        self.assertEqual(recap(result.stdout)["controller"]["changed"], 0)


class RoleTasksTest(unittest.TestCase):
    workspace: Path
    volume: str

    @classmethod
    def prepare(cls) -> Path:
        workspace = tempfile.TemporaryDirectory()
        cls.addClassCleanup(workspace.cleanup)
        cls.workspace = Path(workspace.name)
        cls.volume = f"animonio-download-test-{os.getpid()}-{cls.__name__.lower()}"
        subprocess.run(["docker", "volume", "create", cls.volume], capture_output=True, check=True)
        cls.addClassCleanup(
            subprocess.run, ["docker", "volume", "rm", cls.volume], capture_output=True, check=False
        )
        source = cls.workspace / "source"
        source.mkdir()
        return source

    @classmethod
    def role_tasks(cls, tasks: str, variables: dict[str, Any]) -> subprocess.CompletedProcess[str]:
        playbook = cls.workspace / f"{tasks}.yml"
        playbook.write_text(ROLE_TASKS_PLAYBOOK.format(tasks=tasks), encoding="utf-8")
        values = cls.workspace / f"{tasks}.json"
        values.write_text(json.dumps(variables), encoding="utf-8")
        return subprocess.run(
            [
                *("docker", "run", "--rm", "--volume", f"{ROOT}:/workspace:ro"),
                *("--volume", f"{cls.workspace}:/test:ro", "--volume", f"{cls.volume}:/models"),
                *cache_arguments(),
                *("--workdir", "/workspace", "--entrypoint", "ansible-playbook"),
                image("ANIMONIO_CONTROLLER_IMAGE"),
                *("--extra-vars", f"@/test/{values.name}", f"/test/{playbook.name}"),
            ],
            capture_output=True,
            check=False,
            text=True,
        )

    @classmethod
    def listing(cls, kind: str = "f") -> str:
        return subprocess.run(
            [
                *("docker", "run", "--rm", "--volume", f"{cls.volume}:/models"),
                *("--entrypoint", "find", image("ANIMONIO_CONTROLLER_IMAGE")),
                *("/models", "-mindepth", "1", "-type", kind, "-printf", "%P %s %u %m\n"),
            ],
            capture_output=True,
            check=True,
            text=True,
        ).stdout


class ModelDownloadTest(RoleTasksTest):
    first: subprocess.CompletedProcess[str]
    downloaded: str
    second: subprocess.CompletedProcess[str]
    tampered: subprocess.CompletedProcess[str]
    after_tampering: str
    unknown: subprocess.CompletedProcess[str]

    @classmethod
    def setUpClass(cls) -> None:
        source = cls.prepare()
        files = {
            "flux.safetensors": b"diffusion",
            "vae.safetensors": b"decoder!",
            "qwen.safetensors": b"other",
            "unused.safetensors": b"never",
            "tampered.safetensors": b"tampered",
        }
        for name, data in files.items():
            (source / name).write_bytes(data)

        def model(*names: str) -> dict[str, Any]:
            folders = {"vae.safetensors": "vae"}
            return {
                "description": "A model.",
                "project": "https://example.org",
                "files": [
                    model_file(folders.get(name, "diffusion_models"), name, sha256(files[name]))
                    for name in names
                ],
            }

        tampered = model()
        tampered["files"] = [
            model_file("vae", "tampered.safetensors", sha256(b"what the manifest pins"))
        ]
        download = {
            "animonio_comfyui_models_directory": "/models",
            "animonio_comfyui_manifest": {
                "base": model("flux.safetensors", "vae.safetensors"),
                "extra": model("vae.safetensors", "qwen.safetensors"),
                "unused": model("unused.safetensors"),
                "tampered": tampered,
            },
            "animonio_comfyui_base_models": ["base"],
            "animonio_comfyui_models": ["extra"],
        }
        cls.first = cls.role_tasks("download", download)
        cls.downloaded = cls.listing()
        cls.second = cls.role_tasks("download", download)
        cls.tampered = cls.role_tasks(
            "download", {**download, "animonio_comfyui_models": ["extra", "tampered"]}
        )
        cls.after_tampering = cls.listing()
        cls.unknown = cls.role_tasks(
            "models", {"animonio_comfyui_models": ["sdxl", "flux2-klein-4b"]}
        )

    def test_the_base_and_the_enabled_models_land_in_the_folder_of_their_kind(self) -> None:
        self.assertEqual(self.first.returncode, 0, self.first.stdout[-4000:])
        self.assertGreater(recap(self.first.stdout)["localhost"]["changed"], 0)
        self.assertEqual(
            sorted(self.downloaded.splitlines()),
            [
                "diffusion_models/flux.safetensors 9 root 644",
                "diffusion_models/qwen.safetensors 5 root 644",
                "vae/vae.safetensors 8 root 644",
            ],
        )
        self.assertEqual(self.first.stdout.count("vae/vae.safetensors)"), 1)

    def test_files_that_match_their_checksum_are_not_downloaded_again(self) -> None:
        self.assertEqual(self.second.returncode, 0, self.second.stdout[-4000:])
        self.assertEqual(recap(self.second.stdout)["localhost"]["changed"], 0)

    def test_a_checksum_mismatch_fails_the_deploy_and_keeps_the_file_out(self) -> None:
        self.assertNotEqual(self.tampered.returncode, 0)
        self.assertIn(f"did not match {sha256(b'what the manifest pins')}", self.tampered.stdout)
        self.assertEqual(recap(self.tampered.stdout)["localhost"]["failed"], 1)
        self.assertEqual(self.after_tampering, self.downloaded)

    def test_models_the_manifest_does_not_list_are_refused(self) -> None:
        self.assertNotEqual(self.unknown.returncode, 0)
        self.assertIn(
            "animonio_comfyui_models names sdxl, which the model manifest does not list; "
            "it lists birefnet, flux2-klein-4b, infinitetalk, qwen-image-2512, "
            "qwen-image-edit-2511, qwen-image-layered, z-image-turbo",
            self.unknown.stdout,
        )
        self.assertEqual(recap(self.unknown.stdout)["localhost"]["changed"], 0)


def ollama_manifest(blobs: dict[str, bytes]) -> dict[str, Any]:
    def layer(kind: str, data: bytes) -> dict[str, Any]:
        return {"mediaType": kind, "digest": f"sha256:{sha256(data)}", "size": len(data)}

    return {
        "schemaVersion": 2,
        "mediaType": "application/vnd.docker.distribution.manifest.v2+json",
        "config": layer("application/vnd.docker.container.image.v1+json", blobs["config"]),
        "layers": [
            layer(f"application/vnd.ollama.image.{name}", data)
            for name, data in blobs.items()
            if name != "config"
        ],
    }


class OllamaStoreTest(RoleTasksTest):
    manifest: dict[str, Any]
    first: subprocess.CompletedProcess[str]
    files: str
    folders: str
    stored: str
    second: subprocess.CompletedProcess[str]
    tampered: subprocess.CompletedProcess[str]
    after_tampering: str

    @classmethod
    def stored_manifest(cls, path: str) -> str:
        return subprocess.run(
            [
                *("docker", "run", "--rm", "--volume", f"{cls.volume}:/models"),
                *("--entrypoint", "cat", image("ANIMONIO_CONTROLLER_IMAGE"), f"/models/{path}"),
            ],
            capture_output=True,
            check=False,
            text=True,
        ).stdout

    @classmethod
    def setUpClass(cls) -> None:
        source = cls.prepare()
        blobs = {"config": b"{}", "model": b"weights", "template": b"{{ .Prompt }}"}
        (source / "blobs").mkdir()
        for data in blobs.values():
            (source / "blobs" / f"sha256:{sha256(data)}").write_bytes(data)
        cls.manifest = ollama_manifest(blobs)
        store = {
            "animonio_llm_models_directory": "/models",
            "animonio_llm_registry": "file:///test/source",
            "animonio_llm_manifest": cls.manifest,
        }
        cls.first = cls.role_tasks("ollama", store)
        cls.files = cls.listing()
        cls.folders = cls.listing("d")
        cls.stored = cls.stored_manifest("manifests/registry.ollama.ai/library/qwen3/4b")
        cls.second = cls.role_tasks("ollama", store)
        tampered = ollama_manifest({**blobs, "params": b"what the manifest pins"})
        (source / "blobs" / f"sha256:{sha256(b'what the manifest pins')}").write_bytes(b"other")
        cls.tampered = cls.role_tasks(
            "ollama",
            {**store, "animonio_llm_manifest": tampered, "animonio_llm_model": "tampered:1b"},
        )
        cls.after_tampering = cls.listing()

    def test_the_blobs_and_the_manifest_form_an_ollama_model_store(self) -> None:
        self.assertEqual(self.first.returncode, 0, self.first.stdout[-4000:])
        digests = [layer["digest"] for layer in [self.manifest["config"], *self.manifest["layers"]]]
        sizes = [layer["size"] for layer in [self.manifest["config"], *self.manifest["layers"]]]
        manifest = "manifests/registry.ollama.ai/library/qwen3/4b"
        self.assertEqual(
            sorted(self.files.splitlines()),
            sorted(
                [
                    *(
                        f"blobs/{digest.replace(':', '-')} {size} root 644"
                        for digest, size in zip(digests, sizes, strict=True)
                    ),
                    f"{manifest} {len(self.stored)} root 644",
                ]
            ),
        )
        self.assertEqual(json.loads(self.stored), self.manifest)

    def test_only_the_folders_ollama_writes_belong_to_its_user(self) -> None:
        owners = {line.split()[0]: line.split()[2:] for line in self.folders.splitlines()}
        self.assertEqual(
            owners,
            {
                "blobs": ["root", "755"],
                "manifests": ["root", "755"],
                "manifests/registry.ollama.ai": ["root", "755"],
                "manifests/registry.ollama.ai/library": ["root", "755"],
                "manifests/registry.ollama.ai/library/qwen3": ["root", "755"],
                "manifests-v2": ["10001", "755"],
                "metadata": ["10001", "755"],
            },
        )

    def test_blobs_that_match_their_digest_are_not_downloaded_again(self) -> None:
        self.assertEqual(self.second.returncode, 0, self.second.stdout[-4000:])
        self.assertEqual(recap(self.second.stdout)["localhost"]["changed"], 0)

    def test_a_digest_mismatch_fails_the_deploy_before_the_manifest_names_the_blob(self) -> None:
        self.assertNotEqual(self.tampered.returncode, 0)
        self.assertIn(f"did not match {sha256(b'what the manifest pins')}", self.tampered.stdout)
        self.assertEqual(recap(self.tampered.stdout)["localhost"]["failed"], 1)
        self.assertEqual(self.after_tampering, self.files)


class ControllerAnsibleTest(unittest.TestCase):
    workspace: tempfile.TemporaryDirectory[str]
    password: Path

    @classmethod
    def setUpClass(cls) -> None:
        cls.workspace = tempfile.TemporaryDirectory()
        root = new_inventory(Path(cls.workspace.name))
        cls.password = root / "vault-password"
        cls.password.write_text("correct horse battery staple\n", encoding="utf-8")
        (root / "hosts.yml").write_text(INVENTORY, encoding="utf-8")
        group_vars = root / "group_vars" / "animonio_servers"
        group_vars.mkdir(parents=True)
        secret = group_vars / "vault.yml"
        secret.write_text("docker_log_max_file: 5\n", encoding="utf-8")
        subprocess.run(
            [
                str(Path(sys.executable).parent / "ansible-vault"),
                "encrypt",
                "--vault-password-file",
                str(cls.password),
                str(secret),
            ],
            capture_output=True,
            check=True,
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.workspace.cleanup()

    def test_inventory_check_reads_a_vault_encrypted_inventory(self) -> None:
        result = make(
            *("inventory-check", f"WORKSPACE={self.workspace.name}", "INVENTORY=test"),
            f"VAULT_PASSWORD_FILE={self.password}",
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_every_committed_inventory_passes_the_check(self) -> None:
        for inventory in sorted(path for path in (ROOT / "inventories").iterdir() if path.is_dir()):
            with self.subTest(inventory=inventory.name):
                result = make(
                    *("inventory-check", "WORKSPACE=.", f"INVENTORY={inventory.name}"),
                    f"VAULT_PASSWORD_FILE={self.password}",
                )
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_inventory_check_rejects_a_schema_violation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            hosts = new_inventory(Path(directory)) / "hosts.yml"
            hosts.write_text(INVENTORY + "      colour: red\n", encoding="utf-8")
            result = make(
                *("inventory-check", f"WORKSPACE={directory}", "INVENTORY=test"),
                f"VAULT_PASSWORD_FILE={self.password}",
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("controller: colour is not declared in the inventory schema", result.stderr)
        self.assertIn("controller: docker_log_max_file is required for local hosts", result.stderr)

    def test_vault_encrypt_encrypts_in_place_and_keeps_the_owner(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            secret = new_inventory(Path(directory)) / "vault.yml"
            secret.write_text("docker_log_max_file: 5\n", encoding="utf-8")
            result = make(
                *("vault-encrypt", f"WORKSPACE={directory}", "FILE=inventories/test/vault.yml"),
                f"VAULT_PASSWORD_FILE={self.password}",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(secret.read_text(encoding="utf-8").startswith("$ANSIBLE_VAULT;"))
            self.assertEqual(secret.stat().st_uid, os.getuid())

    def test_inventory_check_rejects_a_wrong_vault_password(self) -> None:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt") as wrong:
            wrong.write("wrong\n")
            wrong.flush()
            result = make(
                *("inventory-check", f"WORKSPACE={self.workspace.name}", "INVENTORY=test"),
                f"VAULT_PASSWORD_FILE={wrong.name}",
            )
        self.assertNotEqual(result.returncode, 0)
