from __future__ import annotations

import json
import math
import shutil
import wave
from dataclasses import dataclass
from functools import cache
from typing import TYPE_CHECKING

import numpy as np

from animonio import textfile
from animonio.character.figure.contract import FOUR_LEGGED, JAW

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from animonio.character.figure.contract import Turn
    from animonio.stages.compose.acting.direct import Role, Scenery

    type Array = np.ndarray[tuple[int, ...], np.dtype[np.float64]]

CALLS = "calls.json"
FOLDER = "calls"
SAMPLE = "<i2"
PLACES = 4
FIRST = 0.35
GAPE = 28.0
OPEN = "mouth/d"
EARLY = 1e-6


@dataclass(frozen=True)
class Call:
    """Args:
    starts: when a character makes a sound, in seconds of the video.
    file: the WAV file with the sound.
    """

    starts: float
    file: Path


def calls(role: Role) -> list[Call]:
    """Returns every sound that the acts of a character have it make, in the order of time."""
    figure = role.figure
    sounds = figure.definition.sounds
    return [
        Call(one.starts, figure.directory / sounds[one.act.sound].file)
        for one in role.begun
        if one.act.sound is not None
    ]


@cache
def loudness(file: Path, fps: int, late: float) -> Array:
    """Args:
    file: a WAV file with 16 bits per sample.
    fps: the frame rate of the video.
    late: how long after the start of a frame the sound starts, in seconds.

    Returns how loud it is in each frame from that one on, from 0 to 1 in its loudest one.
    """
    with wave.open(str(file)) as opened:
        rate, channels = opened.getframerate(), opened.getnchannels()
        samples = np.frombuffer(opened.readframes(opened.getnframes()), SAMPLE)
    waves = samples.reshape(-1, channels).astype(np.float64)
    energy = np.concatenate([np.zeros(round(late * rate)), (waves**2).mean(axis=1)])
    frames = np.arange(len(energy)) * fps // rate
    loud = np.sqrt(np.bincount(frames, energy) / np.bincount(frames))
    return np.asarray(loud / max(1.0, float(loud.max())))


def opened(made: Sequence[Call], frame: int, fps: int) -> float:
    """Args:
    made: the sounds that a character makes.
    frame: a frame of the video.
    fps: its frame rate.

    Returns how far the mouth is open then, from 0 to 1: as far as the sound is loud, and never
    closed in the frame in which it starts.
    """
    found = 0.0
    for call in made:
        first = math.floor(call.starts * fps + EARLY)
        since = frame - first
        loud = loudness(call.file, fps, max(0.0, round(call.starts - first / fps, PLACES)))
        if 0 <= since < len(loud):
            found = max(found, float(loud[since]), 0 if since else FIRST)
    return found


def voiced(
    role: Role, turns: Mapping[str, Turn], shapes: Mapping[str, float], part: float
) -> tuple[dict[str, Turn], dict[str, float]]:
    """Args:
    role: the character.
    turns: how its bones are turned.
    shapes: how strongly each shape key shows.
    part: how far a sound opens its mouth, from 0 to 1.

    Returns both with its mouth at least that far open: the jaw of a muzzle, or the lips.
    """
    if part == 0:
        return dict(turns), dict(shapes)
    if role.figure.skeleton.kind == FOUR_LEGGED:
        x, y, z, twist = turns[JAW]
        return {**turns, JAW: (max(x, part * GAPE), y, z, twist)}, dict(shapes)
    return dict(turns), {**shapes, OPEN: max(part, shapes.get(OPEN, 0))}


def write(directed: Mapping[str, Scenery], work: Path) -> None:
    """Args:
    directed: every scene with what its characters do, by its id.
    work: the work directory, which receives the sounds that they make and when.
    """
    folder = work / FOLDER
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir()
    found: dict[str, list[dict[str, object]]] = {}
    for scene, scenery in directed.items():
        found[scene] = []
        for role in scenery.roles.values():
            for call in calls(role):
                figure = role.figure
                inside = call.file.relative_to(figure.directory).as_posix()
                published = f"{FOLDER}/{figure.id}/{figure.directory.name}/{inside}"
                target = work / published
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(call.file, target)
                found[scene].append({"at": round(call.starts, PLACES), "file": published})
    textfile.write(work / CALLS, json.dumps(found, indent=2) + "\n")
