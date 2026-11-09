from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from animonio import textfile
from animonio.spec.checks import unknown
from animonio.spec.problems import Problem, SpecError
from animonio.stages.captions import cues
from animonio.stages.captions.align import align
from animonio.stages.speech.client import SpeechError, heard, transcribe
from animonio.stages.speech.speak import TAKES, store
from animonio.stages.timeline.layout import TIMELINE, TimelineError, durations

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.spec.engines import Engines, Transcription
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


def build(project: Project, engines: Engines, work: Path) -> Captioned:
    problems = transcription_problems(engines)
    if problems:
        raise SpecError(problems)
    chosen = cast("Transcription", engines.transcription)  # pragma: no mutate
    engine = engines.engines[chosen.engine]
    model = engine.models[chosen.model]
    lengths, spans = durations(project, work), line_spans(project, work)
    language = project.alignment.language
    cache = work / CACHE
    cache.mkdir(parents=True, exist_ok=True)
    document: dict[str, object] = {}
    every: list[cues.Cue] = []
    bad: list[BadTake] = []
    transcribed = 0
    for line in (line for scene in project.scenes for line in scene.lines):
        take = (work / TAKES / f"{line.id}.wav").read_bytes()
        raw = cache / f"{key(chosen, model, language, take)}.json"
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
        document[line.id] = {
            "heard": said,
            "word_error_rate": round(aligned.word_error_rate, 3),
            "words": [
                {"text": word.text, "start": round(word.start, 3), "end": round(word.end, 3)}
                for word in aligned.words
            ],
        }
        if aligned.word_error_rate > project.alignment.max_word_error_rate:
            bad.append(BadTake(line.id, aligned.word_error_rate, said))
        every += cues.cues(aligned.words, *spans[line.id], project.captions)
    textfile.write(work / WORDS, json.dumps(document, indent=2) + "\n")
    textfile.write(work / SRT, cues.srt(every))
    textfile.write(work / VTT, cues.vtt(every))
    return Captioned(work / SRT, work / VTT, transcribed, len(document) - transcribed, tuple(bad))
