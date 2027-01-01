import re
import subprocess
import unittest
from functools import cache

from tests.repository import (
    PINNED_ACTION,
    ROOT,
    WORKFLOWS,
    action_references,
    load_workflow,
    relative,
    workflow_files,
)

TOOLS_BEHIND_MAKE = re.compile(
    r"\b(pytest|ruff|mypy|shellcheck|hadolint|yamllint|ansible-lint|pymarkdown|actionlint|mutmut)\b"
    r"|\buv (sync|run)\b"
)
REPORTS = "build/test-reports/"
GATE_RESULT = re.compile(r"contains\(needs\.\*\.result, '(?P<result>\w+)'\)")
SAFE_TRIGGERS = {"pull_request", "push", "schedule", "workflow_dispatch"}
FORMS = ROOT / ".github" / "ISSUE_TEMPLATE"


@cache
def writes_reports(command: str) -> bool:
    if not command.startswith("make "):
        return False
    dry_run = subprocess.run(
        ["make", "--dry-run", "--no-print-directory", *command.split()[1:]],
        cwd=ROOT,
        capture_output=True,
        check=True,
        text=True,
    )
    return f"--junitxml={REPORTS}" in dry_run.stdout


class WorkflowTest(unittest.TestCase):
    def test_workflows_exist(self) -> None:
        self.assertTrue(workflow_files())

    def test_every_action_is_pinned_to_a_commit_with_its_tag(self) -> None:
        unpinned = [
            f"{relative(path)}: {reference}"
            for path in workflow_files()
            for reference in action_references(path)
            if not reference.startswith("./") and not PINNED_ACTION.match(reference)
        ]
        self.assertEqual(unpinned, [])

    def test_every_workflow_declares_read_only_default_permissions(self) -> None:
        for path in workflow_files():
            with self.subTest(workflow=relative(path)):
                self.assertEqual(load_workflow(path).get("permissions"), {"contents": "read"})

    def test_only_the_image_updates_may_write_and_a_variable_turns_them_off(self) -> None:
        writing = {
            relative(path): (job["permissions"], job.get("if"))
            for path in workflow_files()
            for job in load_workflow(path)["jobs"].values()
            if "permissions" in job
        }
        permissions = {"contents": "write", "pull-requests": "write"}
        self.assertEqual(
            writing,
            {
                ".github/workflows/image-updates.yml": (
                    permissions,
                    "vars.IMAGE_UPDATES != 'off'",
                )
            },
        )

    def test_no_workflow_hands_a_secret_to_the_code_of_a_fork(self) -> None:
        for path in workflow_files():
            with self.subTest(workflow=relative(path)):
                # Exception: YAML 1.1 reads the bare key on as a boolean, so PyYAML keys it by True.
                triggers = set(load_workflow(path)[True])
                self.assertLessEqual(triggers, SAFE_TRIGGERS)
                self.assertNotRegex(path.read_text(encoding="utf-8"), r"\bsecrets\b")

    def test_neither_a_workflow_nor_the_image_updater_merges(self) -> None:
        updater = sorted((ROOT / "src/animonio/maintenance/images").glob("*.py"))
        self.assertTrue(updater)
        merging = [
            relative(path)
            for path in [*workflow_files(), *updater]
            if "merge" in path.read_text(encoding="utf-8").lower()
        ]
        self.assertEqual(merging, [])

    def test_every_job_has_a_timeout(self) -> None:
        for path in workflow_files():
            for name, job in load_workflow(path)["jobs"].items():
                with self.subTest(workflow=relative(path), job=name):
                    self.assertIsInstance(job.get("timeout-minutes"), int)

    def test_steps_call_make_instead_of_the_tools_it_wraps(self) -> None:
        offenders = [
            f"{relative(path)}: {step['run']}"
            for path in workflow_files()
            for job in load_workflow(path)["jobs"].values()
            for step in job["steps"]
            if "run" in step and TOOLS_BEHIND_MAKE.search(step["run"])
        ]
        self.assertEqual(offenders, [])

    def test_deploy_tests_run_unfiltered_on_every_pull_request(self) -> None:
        workflow = load_workflow(WORKFLOWS / "ci.yml")
        # Exception: YAML 1.1 reads the bare key on as a boolean, so PyYAML keys triggers by True.
        self.assertIsNone(workflow[True]["pull_request"])
        jobs = workflow["jobs"]
        deploy = [
            name
            for name, job in jobs.items()
            if any(step.get("run") == "make test-deploy" for step in job["steps"])
        ]
        self.assertEqual(len(deploy), 1)
        self.assertNotIn("if", jobs[deploy[0]])

    def test_ci_passed_needs_every_other_job_and_fails_on_any_other_result(self) -> None:
        jobs = load_workflow(WORKFLOWS / "ci.yml")["jobs"]
        gate = jobs["gate"]
        self.assertEqual(gate["name"], "CI passed")
        self.assertEqual(gate["if"], "always()")
        self.assertEqual(sorted(gate["needs"]), sorted(set(jobs) - {"gate"}))
        failing = gate["steps"][0]
        self.assertEqual(failing["run"], "exit 1")
        self.assertEqual(
            {match["result"] for match in GATE_RESULT.finditer(failing["if"])},
            {"failure", "cancelled", "skipped"},
        )

    def test_every_job_that_writes_reports_uploads_them_last_even_when_it_fails(self) -> None:
        for path in workflow_files():
            for name, job in load_workflow(path)["jobs"].items():
                if not any(writes_reports(step.get("run", "")) for step in job["steps"]):
                    continue
                with self.subTest(workflow=relative(path), job=name):
                    last = job["steps"][-1]
                    self.assertTrue(last.get("uses", "").startswith("actions/upload-artifact@"))
                    self.assertEqual(
                        (last.get("if"), last["with"]["path"], last["with"]["if-no-files-found"]),
                        ("always()", REPORTS, "error"),
                    )

    def test_checkouts_do_not_persist_credentials(self) -> None:
        for path in workflow_files():
            for job in load_workflow(path)["jobs"].values():
                for step in job["steps"]:
                    if step.get("uses", "").startswith("actions/checkout@"):
                        with self.subTest(workflow=relative(path)):
                            persist = step["with"]["persist-credentials"]
                            self.assertIsInstance(persist, bool)
                            self.assertFalse(persist)


class IssueFormTest(unittest.TestCase):
    def test_every_form_is_complete_and_warns_that_everybody_can_read_it(self) -> None:
        forms = sorted(path for path in FORMS.glob("*.yml") if path.name != "config.yml")
        self.assertTrue(forms)
        for path in forms:
            with self.subTest(form=path.name):
                form = load_workflow(path)
                self.assertLessEqual({"name", "description", "body"}, form.keys())
                first, *fields = form["body"]
                self.assertEqual(first["type"], "markdown")
                self.assertIn("Everybody can read this issue", first["attributes"]["value"])
                names = [field["id"] for field in fields]
                self.assertEqual(len(names), len(set(names)))
                self.assertTrue(all(field["attributes"]["label"] for field in fields))
                self.assertTrue(any(field.get("validations") for field in fields))
