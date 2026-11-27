import os
import re
import subprocess
from functools import cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
CACHE_HOSTS = ROOT / "cache" / "hosts.txt"
SYSTEM_CERTIFICATES = "/etc/ssl/certs/ca-certificates.crt"
# Exception: a vendored bundle stays byte for byte the release it pins, so the text rules skip it.
VENDORED = {
    ROOT / "src" / "animonio" / "stages" / "compose" / "static" / "pixi" / "pixi.min.js": (
        "a2c8ff6d25df3c712e87c7e4a2ddd9e2e2387e2fba01ee9f26d935ed183c0a3b",
        "PixiJS - v8.23.0",
    )
}
PINNED_ACTION = re.compile(
    r"^(?P<repo>[\w.-]+/[\w.-]+)(?P<path>/[\w./-]+)?@(?P<sha>[0-9a-f]{40}) # (?P<tag>v[\w.-]+)$"
)
RECAP = re.compile(
    r"^(?P<host>\S+)\s+: ok=(?P<ok>\d+)\s+changed=(?P<changed>\d+)\s+"
    r"unreachable=(?P<unreachable>\d+)\s+failed=(?P<failed>\d+)",
    re.MULTILINE,
)
TERMINAL_UNITS = (
    "getty.target",
    "getty-static.service",
    "getty@tty1.service",
    "autovt@tty1.service",
    "serial-getty@ttyS0.service",
    "console-getty.service",
    "systemd-vconsole-setup.service",
)


@cache
def repository_files() -> tuple[Path, ...]:
    listing = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        check=True,
        text=True,
    ).stdout
    paths = (ROOT / name for name in listing.split("\0") if name)
    return tuple(sorted(path for path in paths if path.is_file()))


def files_with_suffix(suffix: str) -> tuple[Path, ...]:
    return tuple(path for path in repository_files() if path.suffix == suffix)


def relative(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def workflow_files() -> tuple[Path, ...]:
    return tuple(
        path for path in repository_files() if path.parent == WORKFLOWS and path.suffix == ".yml"
    )


def load_workflow(path: Path) -> dict[Any, Any]:
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        message = f"{relative(path)} is not a YAML mapping"
        raise TypeError(message)
    return document


def recap(output: str) -> dict[str, dict[str, int]]:
    return {
        match["host"]: {key: int(match[key]) for key in ("ok", "changed", "unreachable", "failed")}
        for match in RECAP.finditer(output)
    }


def action_references(path: Path) -> list[str]:
    pattern = re.compile(r"^\s*(?:-\s+)?uses:\s*(?P<ref>.+?)\s*$")
    return [
        match.group("ref")
        for line in path.read_text(encoding="utf-8").splitlines()
        if (match := pattern.match(line))
    ]


def cache_hosts() -> list[str]:
    return CACHE_HOSTS.read_text(encoding="utf-8").split()


def cache_address() -> str:
    return os.environ["ANIMONIO_CACHE_ADDRESS"]


def cache_host_arguments() -> list[str]:
    address = cache_address()
    return [
        argument
        for host in cache_hosts()
        if address
        for argument in ("--add-host", f"{host}:{address}")
    ]


def cache_arguments() -> list[str]:
    certificates = os.environ["ANIMONIO_CACHE_CERTIFICATES"]
    if not certificates:
        return []
    return [
        *cache_host_arguments(),
        *("--volume", f"{certificates}:{SYSTEM_CERTIFICATES}:ro"),
        *("--env", f"SSL_CERT_FILE={SYSTEM_CERTIFICATES}"),
        *("--env", f"REQUESTS_CA_BUNDLE={SYSTEM_CERTIFICATES}"),
        *("--env", "HF_HUB_DISABLE_XET=1"),
    ]


def cache_variable() -> dict[str, object]:
    address = cache_address()
    return {"address": address, "hosts": cache_hosts()} if address else {}
