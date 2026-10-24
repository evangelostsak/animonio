import re
import unittest

from tests.repository import (
    PINNED_ACTION,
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

    def test_checkouts_do_not_persist_credentials(self) -> None:
        for path in workflow_files():
            for job in load_workflow(path)["jobs"].values():
                for step in job["steps"]:
                    if step.get("uses", "").startswith("actions/checkout@"):
                        with self.subTest(workflow=relative(path)):
                            persist = step["with"]["persist-credentials"]
                            self.assertIsInstance(persist, bool)
                            self.assertFalse(persist)
