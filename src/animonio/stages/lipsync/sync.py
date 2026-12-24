from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from animonio import textfile
from animonio.character.figure.definition import KIND
from animonio.character.figure.files import Figure
from animonio.character.frozen import load_version
from animonio.character.layers import EXTENDED_MOUTHS
from animonio.stages.lipsync.rhubarb import (
    RECOGNIZER,
    VERSION,
    LipSyncError,
    analyse,
    check_version,
    mouth_cues,
)
from animonio.stages.speech.speak import TAKES, store

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.character.load import Character
    from animonio.spec.models import Project

CACHE = "cache/cues"
CUES = "cues"
LIP_SYNCED = frozenset({"recipe", "generated", "puppet", KIND})


@dataclass(frozen=True)
class Synced:
    directory: Path
    analysed: int
    cached: int


def extended_shapes(character: Character | Figure) -> str:
    return "".join(
        name.removeprefix("mouth/").upper()
        for name in EXTENDED_MOUTHS
        if isinstance(character, Figure) or name in character.layers
    )


def mouth_shapes(project: Project, characters: Path) -> dict[str, str]:
    speakers = {line.speaker for scene in project.scenes for line in scene.lines}
    shapes: dict[str, str] = {}
    for speaker in sorted(speaker for speaker in speakers if speaker is not None):
        character = load_version(characters, project.characters[speaker].ref)
        if character.definition.kind in LIP_SYNCED:
            shapes[speaker] = extended_shapes(character)
    return shapes


def key(take: bytes, dialog: str, shapes: str) -> str:
    identity = {
        "rhubarb": VERSION,
        "recognizer": RECOGNIZER,
        "take": hashlib.sha256(take).hexdigest(),
        "dialog": dialog,
        "extended_shapes": shapes,
    }
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


def sync(project: Project, characters: Path, work: Path) -> Synced:
    shapes = mouth_shapes(project, characters)
    cache, cues = work / CACHE, work / CUES
    jobs = []
    for line in (line for scene in project.scenes for line in scene.lines):
        if line.speaker not in shapes:
            continue
        take = work / TAKES / f"{line.id}.wav"
        if not take.is_file():
            message = f"line {line.id}: no take at {take}; run animonio speak first"
            raise LipSyncError(message)
        extended = shapes[line.speaker]
        raw = cache / f"{key(take.read_bytes(), line.text, extended)}.json"
        jobs.append((line, take, extended, raw))
    if any(not raw.is_file() for *_, raw in jobs):
        check_version()
    cache.mkdir(parents=True, exist_ok=True)
    cues.mkdir(exist_ok=True)
    analysed = 0
    for line, take, extended, raw in jobs:
        cached = raw.is_file()
        try:
            if cached:
                data = raw.read_bytes()
            else:
                dialog = raw.with_suffix(".txt")
                textfile.write(dialog, line.text)
                data = analyse(take, dialog, extended)
            timed = mouth_cues(data)
        except LipSyncError as error:
            message = f"line {line.id}: {error}"
            raise LipSyncError(message) from None
        if not cached:
            store(raw, data)
            analysed += 1
        document = {
            "rhubarb": VERSION,
            "cues": [{"start": cue.start, "end": cue.end, "shape": cue.value} for cue in timed],
        }
        textfile.write(cues / f"{line.id}.json", json.dumps(document, indent=2) + "\n")
    wanted = {f"{line.id}.json" for line, *_ in jobs}
    for stale in cues.glob("*.json"):
        if stale.name not in wanted:
            stale.unlink()
    return Synced(cues, analysed, len(jobs) - analysed)
