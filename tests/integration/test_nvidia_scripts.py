import os
import subprocess
import unittest

import yaml

from tests.repository import ROOT

SCRIPTS = ROOT / "scripts" / "system" / "nvidia"
PINS = yaml.safe_load((ROOT / "roles" / "nvidia" / "vars" / "main.yml").read_text(encoding="utf-8"))


def script(name: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(SCRIPTS / name)], capture_output=True, check=False, text=True
    )


@unittest.skipIf(os.geteuid() == 0, "these tests need a user without root")
class NvidiaScriptsTest(unittest.TestCase):
    def test_install_reads_the_role_pin_then_refuses_to_run_without_root(self) -> None:
        result = script("install.sh")
        self.assertEqual(result.returncode, 1)
        version = PINS["nvidia_toolkit_version"]
        self.assertEqual(
            result.stdout, f"[nvidia] NVIDIA Container Toolkit {version} for this workstation\n"
        )
        self.assertEqual(
            result.stderr,
            "[nvidia] error: install.sh must run as root; run make nvidia-toolkit-install\n",
        )

    def test_remove_refuses_to_run_without_root(self) -> None:
        result = script("remove.sh")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(
            result.stderr,
            "[nvidia] error: remove.sh must run as root; run make nvidia-toolkit-remove\n",
        )
