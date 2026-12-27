from datetime import UTC, datetime

from animonio.maintenance.images.pins import Image, Rule

NOW = datetime(2026, 12, 21, 5, 0, tzinfo=UTC)
HELD = Rule("stays below 25", (25,), "24 has long-term support")
FIXED = Rule("stays as it is", None, "newer ones crash")
CANDIDATE = Rule("may be a prerelease", None, "it has no stable version")


def digest(digit: str) -> str:
    return f"sha256:{digit * 64}"


def image(name: str, tag: str, digit: str) -> Image:
    return Image(name, tag, digest(digit))
