import re
import unittest

from tests.repository import (
    PINNED_ACTION,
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

    def test_deploy_tests_run_unfiltered_on_every_pull_request_and_gate_it(self) -> None:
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
        self.assertIn(deploy[0], jobs["gate"]["needs"])

    def test_checkouts_do_not_persist_credentials(self) -> None:
        for path in workflow_files():
            for job in load_workflow(path)["jobs"].values():
                for step in job["steps"]:
                    if step.get("uses", "").startswith("actions/checkout@"):
                        with self.subTest(workflow=relative(path)):
                            persist = step["with"]["persist-credentials"]
                            self.assertIsInstance(persist, bool)
                            self.assertFalse(persist)
