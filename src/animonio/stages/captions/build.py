from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from animonio import textfile
from animonio.spec.checks import unknown
from animonio.spec.problems import Problem, SpecError
from animonio.stages.captions import cues
from animonio.stages.captions.align import Word, align
from animonio.stages.speech.client import SpeechError, heard, transcribe
from animonio.stages.speech.speak import TAKES, store
from animonio.stages.timeline.layout import TIMELINE, TimelineError, durations

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from animonio.spec.engines import Engine, Engines, Transcription
    from animonio.spec.models import Project

CACHE = "cache/transcripts"
WORDS = "words.json"
SRT = "captions.srt"
VTT = "captions.vtt"
MILLISECONDS_PER_SECOND = 1000


@dataclass(frozen=True)
class BadTake:
    line: str
    word_error_rate: float
    heard: str


@dataclass(frozen=True)
class Captioned:
    srt: Path
    vtt: Path
    transcribed: int
    cached: int
    bad: tuple[BadTake, ...]


@dataclass(frozen=True)
class Transcribed:
    path: Path
    words: dict[str, list[Word]]
    transcribed: int
    cached: int
    bad: tuple[BadTake, ...]


@dataclass(frozen=True)
class Transcriber:
    chosen: Transcription
    engine: Engine
    model: str


def transcription_problems(engines: Engines) -> list[Problem]:
    chosen = engines.transcription
    if chosen is None:
        return [Problem("transcription", "is required to time the words of the takes")]
    engine = engines.engines.get(chosen.engine)
    if engine is None:
        return unknown("transcription.engine", "engine", chosen.engine, engines.engines)
    return unknown("transcription.model", "model", chosen.model, engine.models)


def milliseconds(frame: int, fps: int) -> int:
    return round(frame * MILLISECONDS_PER_SECOND / fps)


def line_spans(project: Project, work: Path) -> dict[str, tuple[int, int]]:
    path = work / TIMELINE
    timeline = json.loads(textfile.read(path)) if path.is_file() else {"scenes": []}
    laid = {line["id"]: line for scene in timeline["scenes"] for line in scene["lines"]}
    missing = [line.id for scene in project.scenes for line in scene.lines if line.id not in laid]
    if missing:
        message = f"no timeline in {path} for {', '.join(missing)}; run animonio timeline first"
        raise TimelineError(message)
    return {
        line_id: (
            milliseconds(line["start"], timeline["fps"]),
            milliseconds(line["end"], timeline["fps"]),
        )
        for line_id, line in laid.items()
    }


def key(chosen: Transcription, engine_model: str, language: str | None, take: bytes) -> str:
    identity = {
        "engine": chosen.engine,
        "model": chosen.model,
        "engine_model": engine_model,
        "language": language,
        "take": hashlib.sha256(take).hexdigest(),
    }
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


def transcriber(engines: Engines) -> Transcriber:
    problems = transcription_problems(engines)
    if problems:
        raise SpecError(problems)
    chosen = cast("Transcription", engines.transcription)  # pragma: no mutate
    engine = engines.engines[chosen.engine]
    return Transcriber(chosen, engine, engine.models[chosen.model])


def transcribe_takes(
    project: Project, using: Transcriber, lengths: Mapping[str, float], work: Path
) -> Transcribed:
    engine, model = using.engine, using.model
    language = project.alignment.language
    cache = work / CACHE
    cache.mkdir(parents=True, exist_ok=True)
    document: dict[str, object] = {}
    timed: dict[str, list[Word]] = {}
    bad: list[BadTake] = []
    transcribed = 0
    for line in (line for scene in project.scenes for line in scene.lines):
        take = (work / TAKES / f"{line.id}.wav").read_bytes()
        raw = cache / f"{key(using.chosen, model, language, take)}.json"
        cached = raw.is_file()
        try:
            data = raw.read_bytes() if cached else transcribe(engine, model, language, take)
            words = heard(data)
        except SpeechError as error:
            message = f"line {line.id}: transcription at {engine.url}: {error}"
            raise SpeechError(message) from None
        if not cached:
            store(raw, data)
            transcribed += 1
        aligned = align(line.text, words, lengths[line.id])
        said = " ".join(word.word.strip() for word in words)
        timed[line.id] = [
            Word(word.text, round(word.start, 3), round(word.end, 3)) for word in aligned.words
        ]
        document[line.id] = {
            "heard": said,
            "word_error_rate": round(aligned.word_error_rate, 3),
            "words": [
                {"text": word.text, "start": word.start, "end": word.end} for word in timed[line.id]
            ],
        }
        if aligned.word_error_rate > project.alignment.max_word_error_rate:
            bad.append(BadTake(line.id, aligned.word_error_rate, said))
    textfile.write(work / WORDS, json.dumps(document, indent=2) + "\n")
    return Transcribed(work / WORDS, timed, transcribed, len(document) - transcribed, tuple(bad))


def align_takes(project: Project, engines: Engines, work: Path) -> Transcribed:
    """Args:
    project: the project whose takes are transcribed and aligned to its lines.
    engines: the engines file whose transcription engine and model time the words.
    work: the work directory that holds the takes and receives the transcript cache and
        words.json.

    Returns the timed words of every line in script spelling, rounded to milliseconds.
    """
    return transcribe_takes(project, transcriber(engines), durations(project, work), work)


def write_captions(
    project: Project,
    work: Path,
    spans: Mapping[str, tuple[int, int]],
    words: Mapping[str, Sequence[Word]],
) -> tuple[Path, Path]:
    every = [
        cue
        for line in (line for scene in project.scenes for line in scene.lines)
        for cue in cues.cues(words[line.id], *spans[line.id], project.captions)
    ]
    textfile.write(work / SRT, cues.srt(every))
    textfile.write(work / VTT, cues.vtt(every))
    return work / SRT, work / VTT


def build(project: Project, engines: Engines, work: Path) -> Captioned:
    using = transcriber(engines)
    lengths, spans = durations(project, work), line_spans(project, work)
    timed = transcribe_takes(project, using, lengths, work)
    srt, vtt = write_captions(project, work, spans, timed.words)
    return Captioned(srt, vtt, timed.transcribed, timed.cached, timed.bad)
