import subprocess
import unittest

from tests.image.containers import image
from tests.repository import ROOT

SCRIPTS = "/workspace/scripts/system/nvidia"
NVIDIA_FILES = "find /etc /var/run -name '*nvidia*'"


def as_root(command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--volume",
            f"{ROOT}:/workspace:ro",
            "--entrypoint",
            "bash",
            image("ANIMONIO_CONTROLLER_IMAGE"),
            "-c",
            command,
        ],
        capture_output=True,
        check=False,
        text=True,
    )


class NvidiaScriptsAsRootTest(unittest.TestCase):
    def test_install_without_a_driver_fails_before_changing_anything(self) -> None:
        result = as_root(f"bash {SCRIPTS}/install.sh; status=$?; {NVIDIA_FILES}; exit $status")
        self.assertEqual(result.returncode, 1)
        self.assertIn("[nvidia] error: nvidia-smi finds no working NVIDIA driver", result.stderr)
        self.assertEqual(result.stdout.splitlines()[1:], [])

    def test_remove_on_a_host_without_the_toolkit_succeeds_and_changes_nothing(self) -> None:
        result = as_root(f"bash {SCRIPTS}/remove.sh && {NVIDIA_FILES}")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.splitlines(),
            [
                "[nvidia] removing the NVIDIA Container Toolkit from this workstation",
                "[nvidia] removed; the NVIDIA driver and Docker's configuration are unchanged",
            ],
        )
