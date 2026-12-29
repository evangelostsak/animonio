import json
import re
import shutil
import subprocess
import tempfile
import unittest
import uuid
from pathlib import Path

import yaml

from animonio.maintenance.workspace import FORMAT
from tests.lint.test_makefile import targets
from tests.repository import ROOT, cache_hosts, relative

LOCAL_HOST = yaml.safe_load(
    (ROOT / "inventories" / "local" / "hosts.yml").read_text(encoding="utf-8")
)["animonio_servers"]["hosts"]["controller"]
STACK_DIRECTORY = yaml.safe_load(
    (ROOT / "roles" / "animonio" / "vars" / "main.yml").read_text(encoding="utf-8")
)["animonio_stack_directory"]
PLAYBOOK = "playbooks/site.yml"
PRODUCTION = ("WORKSPACE=.", "INVENTORY=production")
MOUNTED = "/srv/workspace"


def make(*arguments: str, directory: Path = ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["make", "--no-print-directory", *arguments],
        cwd=directory,
        capture_output=True,
        check=False,
        text=True,
    )


def up_commands(*arguments: str) -> tuple[list[str], str, str]:
    result = make("--dry-run", "up", *arguments)
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    commands = result.stdout.replace("\\\n\t", "").splitlines()
    tag = re.findall(r"^docker build --target app --tag animonio/app:(\S+) \.$", commands[0])[0]
    extra_vars = re.findall(r"--extra-vars '([^']+)'", commands[-1])[0]
    return commands, tag, extra_vars


class MakefileBehaviourTest(unittest.TestCase):
    def test_help_lists_every_target_with_its_description(self) -> None:
        result = make("help")
        self.assertEqual(result.returncode, 0)
        listed = {line.split()[0] for line in result.stdout.splitlines() if line.strip()}
        self.assertEqual(listed, set(targets()))

    def test_running_make_without_a_goal_prints_help(self) -> None:
        self.assertEqual(make().stdout, make("help").stdout)

    def test_test_runs_lint_then_unit_then_integration(self) -> None:
        result = make("--dry-run", "test")
        self.assertEqual(result.returncode, 0)
        suites = [
            line.split("pytest tests/")[1].split()[0]
            for line in result.stdout.splitlines()
            if "pytest tests/" in line
        ]
        self.assertEqual(suites, ["lint", "unit", "integration"])

    def test_test_pattern_variable_limits_the_collected_files(self) -> None:
        result = make("--dry-run", "test-unit", "ANIMONIO_TEST_PATTERN=test_cli.py")
        self.assertIn("-o python_files='test_cli.py'", result.stdout)

    def test_deploy_without_inventory_fails_naming_it(self) -> None:
        result = make("deploy", "WORKSPACE=.")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("INVENTORY is required: run 'make deploy INVENTORY=<value>'", result.stderr)

    def test_deploy_checks_the_inventory_then_runs_the_playbook_in_the_controller(self) -> None:
        result = make(
            "--dry-run",
            "deploy",
            *PRODUCTION,
            "VAULT_PASSWORD_FILE=/run/vault-password",
            "SSH_AUTH_SOCK=/run/agent.sock",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.replace("\\\n\t", "").splitlines()
        commands = [line for line in lines if line.startswith("docker run")]
        self.assertEqual(len(commands), 2)
        check, playbook = commands
        self.assertIn("--entrypoint ansible-inventory", check)
        self.assertIn("--entrypoint ansible-playbook", playbook)
        inventory = f"--inventory {MOUNTED}/inventories/production"
        self.assertTrue(playbook.endswith(f"{inventory}  {PLAYBOOK}"))
        for command in commands:
            self.assertIn(inventory, command)
            self.assertIn(f"--volume {ROOT}:/workspace:ro", command)
            self.assertIn(f"--volume {ROOT}:{MOUNTED}:ro", command)
            self.assertIn("--volume /run/vault-password:/run/secrets/vault-password:ro", command)
        self.assertIn("--volume /run/agent.sock:/run/ssh-agent.sock", playbook)
        self.assertNotIn("ssh-agent", check)

    def test_deploy_downloads_straight_from_upstream_even_with_the_cache_on(self) -> None:
        result = make(
            *("--dry-run", "deploy", *PRODUCTION),
            *("VAULT_PASSWORD_FILE=/run/vault-password", "SSH_AUTH_SOCK=/run/agent.sock"),
            *("ANIMONIO_CACHE=true", "CACHE_ADDRESS=10.9.8.7"),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("animonio-cache", result.stdout)
        self.assertNotIn("10.9.8.7", result.stdout)
        self.assertNotIn("--add-host", result.stdout)

    def test_deploy_check_runs_in_check_and_diff_mode(self) -> None:
        result = make(
            "--dry-run",
            "deploy-check",
            *PRODUCTION,
            "VAULT_PASSWORD_FILE=/run/vault-password",
            "SSH_AUTH_SOCK=/run/agent.sock",
        )
        self.assertTrue(
            result.stdout.rstrip().endswith(
                f"--inventory {MOUNTED}/inventories/production --check --diff {PLAYBOOK}"
            )
        )

    def test_deploy_tags_limit_the_playbook_to_the_named_roles(self) -> None:
        result = make(
            "--dry-run",
            "deploy",
            *PRODUCTION,
            "VAULT_PASSWORD_FILE=/run/vault-password",
            "SSH_AUTH_SOCK=/run/agent.sock",
            "TAGS=animonio",
        )
        self.assertTrue(
            result.stdout.rstrip().endswith(
                f"--inventory {MOUNTED}/inventories/production --tags animonio {PLAYBOOK}"
            )
        )

    def test_install_puts_the_pinned_collections_where_ansible_lint_looks(self) -> None:
        collections = f"ANSIBLE_COLLECTIONS_PATH={ROOT}/build/ansible/collections"
        install = make("--dry-run", "install").stdout
        lint = make("--dry-run", "lint-ansible").stdout
        self.assertIn(f"{collections} uv run --frozen ansible-galaxy collection install", install)
        self.assertIn("--requirements-file requirements.yml", install)
        self.assertIn(f"--collections-path {ROOT}/build/ansible/collections --offline", install)
        self.assertIn(f"{collections} uv run --frozen ansible-lint --offline", lint)

    def test_lint_ansible_checks_the_syntax_of_every_playbook(self) -> None:
        lint = make("--dry-run", "lint-ansible").stdout.splitlines()
        command, _, checked = lint[1].partition(" --inventory localhost, ")
        self.assertTrue(command.endswith("ansible-playbook --syntax-check"), command)
        playbooks = [relative(path) for path in (ROOT / "playbooks").glob("*.yml")]
        self.assertEqual(sorted(checked.split()), sorted(playbooks))

    def test_install_ends_by_installing_the_pre_commit_hook(self) -> None:
        install = make("--dry-run", "install").stdout.splitlines()
        self.assertEqual(install[-1], "uv run --frozen pre-commit install")

    def test_up_deploys_the_built_app_image_into_the_controller_through_the_local_inventory(
        self,
    ) -> None:
        for gpu in ("", "false"):
            with self.subTest(gpu=gpu):
                commands, tag, extra_vars = up_commands(f"GPU={gpu}")
                compose = f"ANIMONIO_CONTROLLER_IMAGE=animonio/controller:{tag} docker compose"
                self.assertEqual(
                    commands[1:],
                    [
                        f"docker build --target controller --tag animonio/controller:{tag} .",
                        "mkdir -p build/images/",
                        f"docker image save --output build/images/app.tar animonio/app:{tag}",
                        f"{compose} up --detach --wait controller",
                        (
                            f"{compose} exec -T controller ansible-playbook "
                            "--inventory inventories/local "
                            f"--extra-vars '{extra_vars}' {PLAYBOOK}"
                        ),
                    ],
                )
                self.assertEqual(
                    json.loads(extra_vars),
                    {"animonio_version": tag, "animonio_gpu": False, "animonio_download_cache": {}},
                )
        self.assertEqual(LOCAL_HOST["animonio_image_archive"], "/workspace/build/images/app.tar")
        self.assertEqual(LOCAL_HOST["animonio_image_repository"], "animonio/app")

    def test_up_with_gpu_passes_the_gpus_in_and_enables_them_in_the_local_inventory(self) -> None:
        commands, tag, extra_vars = up_commands("GPU=true")
        compose = f"ANIMONIO_CONTROLLER_IMAGE=animonio/controller:{tag} docker compose"
        self.assertIn(
            f"{compose} --file compose.yml --file compose-gpu.yml up --detach --wait controller",
            commands,
        )
        self.assertEqual(
            json.loads(extra_vars),
            {"animonio_version": tag, "animonio_gpu": True, "animonio_download_cache": {}},
        )
        self.assertNotIn("animonio_gpu", LOCAL_HOST)

    def test_gpu_other_than_true_or_false_is_refused_before_anything_runs(self) -> None:
        result = make("--dry-run", "up", "GPU=yes")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("GPU must be true or false; got yes", result.stderr)

    def test_down_keeps_the_volumes_unless_purge_is_true(self) -> None:
        for purge, suffix in (("", "down"), ("false", "down"), ("true", "down --volumes")):
            with self.subTest(purge=purge):
                result = make("--dry-run", "down", f"PURGE={purge}")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(result.stdout.rstrip().endswith(f"docker compose {suffix}"))

    def test_purge_other_than_true_or_false_is_refused(self) -> None:
        result = make("--dry-run", "down", "PURGE=yes")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("PURGE must be true or false; got yes", result.stderr)

    def test_cache_up_starts_the_pinned_cache_and_cache_down_removes_its_store_on_request(
        self,
    ) -> None:
        result = make("--dry-run", "cache-up", "CACHE_SIZE=5g")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(
            result.stdout.strip(),
            r"^ANIMONIO_CACHE_IMAGE=nginx:[\w.-]+@sha256:[0-9a-f]{64} ANIMONIO_CACHE_SIZE=5g "
            r"docker compose --file cache/compose.yml up --detach --wait$",
        )
        for purge, suffix in (("", "down"), ("false", "down"), ("true", "down --volumes")):
            with self.subTest(purge=purge):
                result = make("--dry-run", "cache-down", f"PURGE={purge}")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(
                    result.stdout.rstrip().endswith(f"--file cache/compose.yml {suffix}")
                )

    def test_cache_switch_other_than_true_or_false_is_refused(self) -> None:
        result = make("--dry-run", "build", "ANIMONIO_CACHE=yes")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ANIMONIO_CACHE must be true or false; got yes", result.stderr)

    def test_builds_without_the_cache_download_straight_from_upstream(self) -> None:
        for switch in ("", "false"):
            with self.subTest(switch=switch):
                result = make("--dry-run", "build", "build-comfyui", f"ANIMONIO_CACHE={switch}")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn("--add-host", result.stdout)
                self.assertNotIn("--secret", result.stdout)
                self.assertNotIn("animonio-cache", result.stdout)

    def test_builds_with_the_cache_resolve_every_cached_host_to_it_and_trust_its_bundle(
        self,
    ) -> None:
        result = make(
            *("--dry-run", "build", "build-comfyui"),
            *("ANIMONIO_CACHE=true", "CACHE_ADDRESS=10.9.8.7"),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        builds = [line for line in result.stdout.splitlines() if line.startswith("docker build ")]
        hosts = " ".join(f"--add-host {host}:10.9.8.7" for host in cache_hosts())
        bundle = f"--secret id=animonio-cache,src={ROOT}/build/cache/certificates.crt"
        self.assertEqual(len(builds), 3)
        for build in builds:
            with self.subTest(build=build):
                self.assertTrue(build.startswith(f"docker build {hosts} {bundle} "))

    def test_a_target_with_the_cache_on_but_not_healthy_fails_naming_the_cache(self) -> None:
        name = f"animonio-cache-absent-{uuid.uuid4().hex[:12]}"
        result = make("build", "ANIMONIO_CACHE=true", f"CACHE_NAME={name}")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(
            f"{name} is not healthy: run 'make cache-up' or set ANIMONIO_CACHE=false "
            "to download straight from upstream",
            result.stderr,
        )
        self.assertNotIn("docker build", result.stdout)

    def test_suites_that_download_check_the_cache_first_and_hermetic_suites_do_not(self) -> None:
        for target, checked in (
            ("test-image", True),
            ("test-e2e", True),
            ("test-golden-update", True),
            ("test-speech", True),
            ("test-deploy", True),
            ("test-unit", False),
            ("test-integration", False),
        ):
            with self.subTest(target=target):
                result = make("--dry-run", target, "ANIMONIO_CACHE=true", "CACHE_ADDRESS=10.9.8.7")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual("animonio-cache is not healthy" in result.stdout, checked)

    def test_up_with_the_cache_sends_the_controller_and_the_stack_through_it(self) -> None:
        result = make("--dry-run", "up", "ANIMONIO_CACHE=true", "CACHE_ADDRESS=10.9.8.7")
        self.assertEqual(result.returncode, 0, result.stderr)
        commands = result.stdout.replace("\\\n\t", "").splitlines()
        certificates = f"{ROOT}/build/cache/certificates.crt"
        started = [command for command in commands if "up --detach --wait controller" in command]
        self.assertEqual(len(started), 1)
        self.assertRegex(
            started[0],
            rf"^ANIMONIO_CACHE_ADDRESS=10\.9\.8\.7 ANIMONIO_CACHE_CERTIFICATES={certificates} "
            r"ANIMONIO_CONTROLLER_IMAGE=\S+ docker compose --file compose\.yml "
            r"--file cache/controller\.yml up --detach --wait controller$",
        )
        extra_vars = json.loads(re.findall(r"--extra-vars '([^']+)'", commands[-1])[0])
        self.assertEqual(
            extra_vars["animonio_download_cache"],
            {"address": "10.9.8.7", "hosts": cache_hosts()},
        )

    def test_nvidia_toolkit_targets_run_their_scripts_with_sudo(self) -> None:
        for action in ("install", "remove"):
            with self.subTest(action=action):
                result = make("--dry-run", f"nvidia-toolkit-{action}")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, f"sudo bash scripts/system/nvidia/{action}.sh\n")

    def test_shell_opens_bash_in_the_controller(self) -> None:
        result = make("--dry-run", "shell")
        self.assertTrue(result.stdout.rstrip().endswith("docker compose exec controller bash"))

    def test_logs_follows_the_stack_inside_the_controller(self) -> None:
        result = make("--dry-run", "logs")
        self.assertTrue(
            result.stdout.rstrip().endswith(
                "docker compose exec -T controller docker compose "
                f"--project-directory {STACK_DIRECTORY} logs --follow"
            )
        )

    def test_ps_lists_the_stack_inside_the_controller(self) -> None:
        result = make("--dry-run", "ps")
        self.assertTrue(
            result.stdout.rstrip().endswith(
                "docker compose exec -T controller docker compose "
                f"--project-directory {STACK_DIRECTORY} ps --all"
            )
        )

    def test_vault_encrypt_without_file_fails_naming_it(self) -> None:
        result = make("vault-encrypt", "WORKSPACE=.")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("FILE is required: run 'make vault-encrypt FILE=<value>'", result.stderr)

    def test_every_target_that_takes_something_of_a_user_needs_a_workspace(self) -> None:
        given = {
            *("CHARACTER=dummy", "ENVIRONMENT=forest", "PROJECT=tour", "INVENTORY=production"),
            *("NAME=production", "ACTION=walk", "OUTPUT=a.svg", "ARCHIVE=a.tar", "FILE=a.yml"),
            *("VAULT_PASSWORD_FILE=password", "SSH_AUTH_SOCK=agent"),
        }
        taking = re.compile(r"\((?:.*, )?(?:WORKSPACE|CHARACTER|ENVIRONMENT|PROJECT|INVENTORY)\b")
        found = {name for name, rest in targets().items() if taking.search(rest)}
        self.assertLessEqual(
            {"render", "deploy", "character-build", "environment-build", "inventory-check"}, found
        )
        for target in sorted(found):
            with self.subTest(target=target):
                result = make(target, *given, "WORKSPACE=")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(
                    f"WORKSPACE is required: run 'make {target} WORKSPACE=<value>'", result.stderr
                )
                self.assertEqual(result.stdout, "")

    def test_a_folder_that_is_no_workspace_of_this_version_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            layout = Path(directory) / "workspace.yml"
            for text in (None, "format: 2\n", "format: 11\n"):
                with self.subTest(text=text):
                    if text is not None:
                        layout.write_text(text, encoding="utf-8")
                    result = make("render", f"WORKSPACE={directory}", "PROJECT=tour")
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(
                        f"{layout} does not say 'format: {FORMAT}': 'animonio workspace check "
                        f"{directory}' says what is wrong",
                        result.stderr,
                    )
                    self.assertEqual(result.stdout, "")
        result = make("render", "WORKSPACE=my videos", "PROJECT=tour")
        self.assertIn("WORKSPACE must be a path without spaces; got my videos", result.stderr)

    def test_render_refuses_a_project_that_the_workspace_does_not_hold(self) -> None:
        for project, message in (
            ("", "PROJECT is required: run 'make render PROJECT=<value>'"),
            (
                "projects/tour",
                (
                    "PROJECT must be a folder below projects/ such as speaking-dummy; got "
                    "projects/tour"
                ),
            ),
            ("tour", "./projects/tour/project.yml is missing"),
        ):
            with self.subTest(project=project):
                result = make("render", "WORKSPACE=.", f"PROJECT={project}")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)
                self.assertEqual(result.stdout, "")

    def test_render_copies_the_project_in_renders_in_the_worker_and_copies_the_files_out(
        self,
    ) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        space = Path(workspace.name)
        (space / "workspace.yml").write_text("format: 1\n", encoding="utf-8")
        (space / "projects" / "tour").mkdir(parents=True)
        (space / "projects" / "tour" / "project.yml").touch()
        result = make("--dry-run", "render", f"WORKSPACE={space}", "PROJECT=tour")
        worker = f"docker compose --project-directory {STACK_DIRECTORY} exec -T worker"
        lines = [line.strip() for line in result.stdout.replace("\\\n", " ").splitlines()]
        flat = " ".join(" ".join(lines).split())
        self.assertIn(f"{worker} rm -rf /var/lib/animonio/input/tour ", flat)
        self.assertIn(
            f"tar --create --file - --directory {space}/projects/tour . "
            "| ANIMONIO_CONTROLLER_IMAGE=",
            flat,
        )
        self.assertIn(
            f"{worker} animonio render --engines /etc/animonio/engines.yml "
            "--characters /var/lib/animonio/input/tour/characters "
            "--environments /var/lib/animonio/input/tour/environments "
            "--workspace /var/lib/animonio/input/tour "
            "--work /var/lib/animonio/work/tour --workers 2 "
            "--output /var/lib/animonio/output/tour/tour.mp4 "
            "/var/lib/animonio/input/tour/project/project.yml || status=$?;",
            flat,
        )
        self.assertIn(
            f"{worker} tar --create --file - --directory /var/lib/animonio/output/tour . "
            f"| tar --extract --file - --directory {space}/videos; exit $status",
            flat,
        )

    def test_golden_update_needs_the_app_image_and_runs_only_the_golden_test(self) -> None:
        commands = make("--dry-run", "test-golden-update").stdout.splitlines()
        self.assertTrue(commands[0].startswith("docker image inspect animonio/app:"), commands[0])
        self.assertTrue(commands[0].endswith("is missing: run 'make build'\" >&2; exit 1; }"))
        self.assertEqual(
            commands[-1],
            "uv run --frozen pytest tests/e2e --junitxml=build/test-reports/e2e.xml  -k golden",
        )

    def test_inventory_new_without_name_fails_naming_it(self) -> None:
        result = make("inventory-new", "WORKSPACE=.")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("NAME is required: run 'make inventory-new NAME=<value>'", result.stderr)

    def test_inventory_new_scaffolds_under_inventories_from_the_schema(self) -> None:
        result = make("--dry-run", "inventory-new", "WORKSPACE=.", "NAME=staging")
        self.assertTrue(
            result.stdout.rstrip().endswith(
                "python -m animonio.maintenance.inventory new --schema inventories/schema.yml"
                " --inventory ./inventories/staging"
            )
        )

    def test_update_images_writes_lists_or_opens_pull_requests(self) -> None:
        command = "uv run --frozen python -m animonio.maintenance.images"
        for arguments, options in (
            ((), ""),
            (("DRY_RUN=false", "PULL_REQUESTS=false"), ""),
            (("DRY_RUN=true",), " --dry-run"),
            (("PULL_REQUESTS=true",), " --pull-requests"),
        ):
            with self.subTest(arguments=arguments):
                result = make("--dry-run", "update-images", *arguments)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.splitlines()[-1].rstrip(), command + options)
        for name in ("DRY_RUN", "PULL_REQUESTS"):
            with self.subTest(name=name):
                result = make("--dry-run", "update-images", f"{name}=yes")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(f"{name} must be true or false; got yes", result.stderr)

    def test_missing_required_variable_fails_naming_it(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            probe = Path(directory) / "Makefile"
            probe.write_text(
                f"include {ROOT / 'Makefile'}\nprobe:\n\t$(call require_var,TARGET_PATH)\n",
                encoding="utf-8",
            )
            missing = make("-f", str(probe), "probe", directory=Path(directory))
            supplied = make("-f", str(probe), "probe", "TARGET_PATH=x", directory=Path(directory))
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn(
            "TARGET_PATH is required: run 'make probe TARGET_PATH=<value>'", missing.stderr
        )
        self.assertEqual(supplied.returncode, 0)

    def test_missing_tool_fails_with_an_install_hint(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            shutil.copy(ROOT / "Makefile", directory)
            result = make("lint-python", directory=Path(directory))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ruff is missing from .venv: run 'make install'", result.stderr)
