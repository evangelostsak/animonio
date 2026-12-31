from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from animonio import textfile
from animonio.spec.problems import SpecError, unknown
from animonio.stages.audio.ffmpeg import FFmpegError
from animonio.stages.speech import audio, recorded
from animonio.stages.speech.audio import AudioError
from animonio.stages.speech.client import SpeechError, synthesize

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.spec.engines import Engines
    from animonio.spec.models import Line, Project, Recording, Speech, Voice
    from animonio.spec.problems import Problem
    from animonio.stages.audio.ffmpeg import FFmpeg
    from animonio.stages.speech.audio import Audio

CACHE = "cache/speech"
RECORDED = "cache/recordings"
TAKES = "takes"
MANIFEST = "takes.json"


@dataclass(frozen=True)
class Spoken:
    manifest: Path
    takes: int
    synthesised: int
    recorded: int

    @property
    def report(self) -> str:
        cached = self.takes - self.synthesised - self.recorded
        said = f"{self.synthesised} synthesised, {cached} from the cache"
        return f"{said}, {self.recorded} recorded" if self.recorded else said


@dataclass(frozen=True)
class Source:
    """Args:
    directory: the directory of the project file, which the paths of recordings start from.
    ffmpeg: runs FFmpeg, only for recordings.
    """

    directory: Path
    ffmpeg: FFmpeg


def engine_problems(project: Project, engines: Engines) -> list[Problem]:
    problems: list[Problem] = []
    for name, voice in project.voices.items():
        engine = engines.engines.get(voice.engine)
        if engine is None:
            problems += unknown(f"voices.{name}.engine", "engine", voice.engine, engines.engines)
        else:
            problems += unknown(f"voices.{name}.model", "model", voice.model, engine.models)
    return problems


def voice_id(project: Project, line: Line) -> str:
    speaks = line.voice if line.speaker is None else project.characters[line.speaker].voice
    return cast("str", speaks)  # pragma: no mutate


def key(voice: Voice, model: str, text: str) -> str:
    identity = {
        "engine": voice.engine,
        "model": voice.model,
        "engine_model": model,
        "voice": voice.voice,
        "settings": voice.settings,
        "text": text,
    }
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


def failure(line: Line, name: str, url: str, problem: str) -> SpeechError:
    return SpeechError(f"line {line.id}: voice {name!r} at {url}: {problem}")


def store(path: Path, data: bytes) -> None:
    partial = path.with_suffix(".part")
    partial.write_bytes(data)
    partial.replace(path)


def recorded_take(
    line: Line, recording: Recording, speech: Speech, source: Source, work: Path
) -> Audio:
    named = f"line {line.id}: recording {recording.file}"
    converted = work / RECORDED / f"{line.id}.wav"
    converted.parent.mkdir(exist_ok=True)
    try:
        read = recorded.read(source.ffmpeg, source.directory / recording.file, converted)
        return audio.trim(read, speech.silence_dbfs, speech.max_pause)
    except AudioError as error:
        message = f"{named} {error}"
        raise SpeechError(message) from None
    except FFmpegError as error:
        message = f"{named}: {error}"
        raise FFmpegError(message, error.output) from None


def speak(project: Project, engines: Engines, work: Path, source: Source) -> Spoken:
    """Args:
    project: a checked project.
    engines: the speech engines, which are asked only for lines without a recording.
    work: the folder that takes, their cache, and their manifest are written to.
    source: what the recordings are read with.
    """
    problems = engine_problems(project, engines)
    if problems:
        raise SpecError(problems)
    speech = project.speech
    cache, takes = work / CACHE, work / TAKES
    cache.mkdir(parents=True, exist_ok=True)
    takes.mkdir(exist_ok=True)
    manifest: dict[str, dict[str, str | float]] = {}
    synthesised = 0
    from_recordings = 0

    def keep(line: Line, take: Audio) -> None:
        (takes / f"{line.id}.wav").write_bytes(audio.encode(take))
        manifest[line.id] = {"take": f"{TAKES}/{line.id}.wav", "duration": take.duration}

    for line in (line for scene in project.scenes for line in scene.lines):
        if line.recording is not None:
            keep(line, recorded_take(line, line.recording, speech, source, work))
            from_recordings += 1
            continue
        name = voice_id(project, line)
        voice = project.voices[name]
        engine = engines.engines[voice.engine]
        model = engine.models[voice.model]
        raw = cache / f"{key(voice, model, line.text)}.wav"
        cached = raw.is_file()
        try:
            data = (
                raw.read_bytes()
                if cached
                else synthesize(engine, model, voice.voice, voice.settings, line.text)
            )
            take = audio.trim(audio.decode(data), speech.silence_dbfs, speech.max_pause)
        except SpeechError as error:
            raise failure(line, name, engine.url, str(error)) from None
        except AudioError as error:
            raise failure(line, name, engine.url, f"the take {error}") from None
        if not cached:
            store(raw, data)
            synthesised += 1
        keep(line, take)
    textfile.write(work / MANIFEST, json.dumps(manifest, indent=2) + "\n")
    return Spoken(work / MANIFEST, len(manifest), synthesised, from_recordings)
