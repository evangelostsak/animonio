from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from animonio import textfile
from animonio.character.freeze import MANIFEST as CHARACTER_MANIFEST
from animonio.environment.frozen import folder
from animonio.pipeline.cache import digest, tree
from animonio.pipeline.log import logged
from animonio.spec.models import HEARD, ImageElement
from animonio.stages.audio import sounds
from animonio.stages.audio.mix import AMBIENCE, EFFECTS, MIX, MUSIC, STEMS, VOICE, describe, mix
from animonio.stages.captions.build import SRT, VTT, WORDS, align_takes, transcriber
from animonio.stages.compose import clips
from animonio.stages.compose.acting.footsteps import STEPS
from animonio.stages.compose.acting.lively import calls
from animonio.stages.compose.acting.lively.told import ACTING
from animonio.stages.compose.acting.surround import refs
from animonio.stages.compose.build import COMPOSITION, compose
from animonio.stages.lipsync import rhubarb
from animonio.stages.lipsync.sync import CUES, sync
from animonio.stages.mux.mux import OUTPUT, POSTER, mux
from animonio.stages.qa import verify
from animonio.stages.render import hyperframes
from animonio.stages.render.video import VIDEO, render
from animonio.stages.speech.speak import MANIFEST, TAKES, Source, speak, voice_id
from animonio.stages.timeline.layout import TIMELINE, write

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from animonio.pipeline.log import Log
    from animonio.spec.engines import Engines
    from animonio.spec.models import Line, Project
    from animonio.stages.audio.ffmpeg import FFmpeg
    from animonio.stages.compose.inputs import Stores
    from animonio.stages.qa.probe import FFprobe
    from animonio.stages.render.port import Progress, Renderer

VERIFICATION = "verification.json"

type Material = dict[str, object]


@dataclass(frozen=True)
class Tools:
    ffmpeg: FFmpeg
    ffprobe: FFprobe
    renderer: Renderer
    capture: verify.Capture
    ffmpeg_version: Callable[[], str]


@dataclass(frozen=True)
class Job:
    project: Project
    path: Path
    engines: Engines
    stores: Stores
    own_files: dict[str, str | None]
    work: Path
    tools: Tools
    ffmpeg_version: str
    progress: Progress


@dataclass(frozen=True)
class Outcome:
    summary: tuple[str, ...]
    warnings: tuple[str, ...]
    failures: tuple[str, ...]


@dataclass(frozen=True)
class Stage:
    name: str
    subject: Callable[[Job], Path]
    inputs: Callable[[Job], Material]
    outputs: Callable[[Job], list[Path]]
    run: Callable[[Job, Log], Outcome]


def said(summary: str) -> Outcome:
    return Outcome((summary,), (), ())


def lines(project: Project) -> list[Line]:
    return [line for scene in project.scenes for line in scene.lines]


def take_files(job: Job) -> dict[str, str | None]:
    return {
        MANIFEST: digest(job.work / MANIFEST),
        **{
            f"{TAKES}/{line.id}.wav": digest(job.work / TAKES / f"{line.id}.wav")
            for line in lines(job.project)
        },
    }


def frozen(job: Job) -> dict[str, dict[str, str | None]]:
    found: dict[str, dict[str, str | None]] = {}
    for name, character in job.project.characters.items():
        character_id, number = character.ref.split("@v")
        manifest = job.stores.characters / character_id / f"v{number}" / CHARACTER_MANIFEST
        found[name] = {"ref": character.ref, "manifest": digest(manifest)}
    return found


def surrounding(job: Job) -> dict[str, str | None]:
    """Returns the digest of the manifest of every environment, by its version."""
    return {
        ref: digest(folder(job.stores.environments, ref) / CHARACTER_MANIFEST)
        for ref in refs(job.project)
    }


def project_file(job: Job) -> Path:
    return job.path


def speak_inputs(job: Job) -> Material:
    project, engines = job.project, job.engines
    spoken: list[object] = []
    for line in lines(project):
        if line.recording is not None:
            recording = digest(job.path.parent / line.recording.file)
            spoken.append({"id": line.id, "recording": recording, "ffmpeg": job.ffmpeg_version})
            continue
        voice = project.voices[voice_id(project, line)]
        model = engines.engines[voice.engine].models[voice.model]
        spoken.append(
            {
                "id": line.id,
                "text": line.text,
                "voice": voice.model_dump(),
                "engine_model": model,
            }
        )
    return {"lines": spoken, "speech": project.speech.model_dump()}


def speak_outputs(job: Job) -> list[Path]:
    return [
        job.work / MANIFEST,
        *(job.work / TAKES / f"{line.id}.wav" for line in lines(job.project)),
    ]


def speak_run(job: Job, log: Log) -> Outcome:
    source = Source(job.path.parent, logged(job.tools.ffmpeg, log))
    return said(speak(job.project, job.engines, job.work, source).report)


def takes_folder(job: Job) -> Path:
    return job.work / TAKES


def align_inputs(job: Job) -> Material:
    using = transcriber(job.engines)
    return {
        "takes": take_files(job),
        "lines": [{"id": line.id, "text": line.text} for line in lines(job.project)],
        "alignment": job.project.alignment.model_dump(),
        "transcription": {**using.chosen.model_dump(), "engine_model": using.model},
    }


def align_outputs(job: Job) -> list[Path]:
    return [job.work / WORDS]


def align_run(job: Job, _: Log) -> Outcome:
    timed = align_takes(job.project, job.engines, job.work)
    limit = job.project.alignment.max_word_error_rate
    return Outcome(
        (f"{timed.transcribed} transcribed, {timed.cached} from the cache",),
        tuple(
            f"line {bad.line}: likely bad take, word error rate {bad.word_error_rate:.2f} "
            f"above {limit:.2f}, heard {bad.heard!r}"
            for bad in timed.bad
        ),
        (),
    )


def lipsync_inputs(job: Job) -> Material:
    return {
        "rhubarb": rhubarb.VERSION,
        "takes": take_files(job),
        "lines": [
            {"id": line.id, "text": line.text, "speaker": line.speaker}
            for line in lines(job.project)
        ],
        "characters": frozen(job),
    }


def lipsync_outputs(job: Job) -> list[Path]:
    return [job.work / CUES]


def lipsync_run(job: Job, _: Log) -> Outcome:
    synced = sync(job.project, job.stores.characters, job.work)
    return said(f"{synced.analysed} analysed, {synced.cached} from the cache")


def manifest_file(job: Job) -> Path:
    return job.work / MANIFEST


def timeline_inputs(job: Job) -> Material:
    project = job.project
    return {
        "takes": digest(job.work / MANIFEST),
        "fps": project.format.fps,
        "timeline": project.timeline.model_dump(),
        "scenes": [
            {
                "id": scene.id,
                "min_duration": scene.min_duration,
                "lines": [{"id": line.id, "hold": line.hold} for line in scene.lines],
            }
            for scene in project.scenes
        ],
        "bpm": None if project.music is None else project.music.bpm,
    }


def timeline_outputs(job: Job) -> list[Path]:
    return [job.work / TIMELINE]


def timeline_run(job: Job, _: Log) -> Outcome:
    return said(write(job.project, job.work).report)


def drawn_assets(project: Project) -> list[str]:
    used = {scene.background for scene in project.scenes if scene.background is not None}
    used |= {
        element.asset
        for scene in project.scenes
        for element in scene.elements
        if isinstance(element, ImageElement)
    }
    return sorted(used.union(clips.used(project)))


def compose_inputs(job: Job) -> Material:
    project, source = job.project, job.path.parent
    return {
        "timeline": digest(job.work / TIMELINE),
        "cues": tree(job.work / CUES),
        "words": digest(job.work / WORDS) if project.captions.burn_in else None,
        "format": project.format.model_dump(),
        "seed": project.seed,
        "captions": project.captions.model_dump(),
        "scenes": [scene.model_dump(exclude=HEARD - {"sounds"}) for scene in project.scenes],
        "characters": frozen(job),
        "environments": surrounding(job),
        "own_files": job.own_files,
        "assets": {
            name: {"path": project.assets[name], "digest": digest(source / project.assets[name])}
            for name in drawn_assets(project)
        },
        "ffmpeg": job.ffmpeg_version if clips.used(project) or refs(project) else None,
    }


def compose_outputs(job: Job) -> list[Path]:
    made = (COMPOSITION, STEPS, calls.CALLS, calls.FOLDER, ACTING)
    return [job.work / name for name in made]


def compose_run(job: Job, log: Log) -> Outcome:
    tools = clips.Tools(logged(job.tools.ffmpeg, log), job.tools.ffprobe)
    composed = compose(job.project, job.path.parent, job.stores, job.work, tools)
    return said(f"{composed.frames} frames at {composed.fps} fps")


def mix_inputs(job: Job) -> Material:
    project, source = job.project, job.path.parent
    music = project.music
    walking = any(scene.footsteps is not None for scene in project.scenes)
    return {
        "timeline": digest(job.work / TIMELINE),
        "takes": take_files(job),
        "music": None if music is None else music.model_dump(),
        "scenes": [scene.model_dump(include=HEARD) for scene in project.scenes],
        "sounds": {name: digest(source / project.assets[name]) for name in sounds.used(project)},
        "steps": digest(job.work / STEPS) if walking else None,
        "calls": [digest(job.work / calls.CALLS), tree(job.work / calls.FOLDER)]
        if sounds.called(project)
        else None,
        "loudness": project.loudness.model_dump(),
        "ffmpeg": job.ffmpeg_version,
    }


def mix_outputs(job: Job) -> list[Path]:
    project = job.project
    stems = [VOICE]
    if project.music is not None:
        stems.append(MUSIC)
    if any(scene.ambience is not None for scene in project.scenes):
        stems.append(AMBIENCE)
    if sounds.effects(project) or sounds.called(project):
        stems.append(EFFECTS)
    return [job.work / MIX, *(job.work / STEMS / name for name in stems)]


def mix_run(job: Job, log: Log) -> Outcome:
    mixed = mix(job.project, job.path.parent, job.work, logged(job.tools.ffmpeg, log))
    return said(describe(mixed))


def composition_folder(job: Job) -> Path:
    return job.work / COMPOSITION


def render_inputs(job: Job) -> Material:
    return {"composition": tree(job.work / COMPOSITION), "hyperframes": hyperframes.VERSION}


def render_outputs(job: Job) -> list[Path]:
    return [job.work / VIDEO]


def render_run(job: Job, log: Log) -> Outcome:
    def progress(done: int, total: int) -> None:
        log.write(f"{done} of {total} frames rendered")
        job.progress(done, total)

    rendered = render(job.project, job.work, job.tools.renderer, progress)
    return said(f"{rendered.frames} frames at {rendered.fps} fps")


def video_file(job: Job) -> Path:
    return job.work / VIDEO


def mux_inputs(job: Job) -> Material:
    return {
        "video": digest(job.work / VIDEO),
        "mix": digest(job.work / MIX),
        "timeline": digest(job.work / TIMELINE),
        "words": digest(job.work / WORDS),
        "captions": job.project.captions.model_dump(),
        "ffmpeg": job.ffmpeg_version,
    }


def mux_outputs(job: Job) -> list[Path]:
    return [job.work / name for name in (OUTPUT, SRT, VTT, POSTER)]


def mux_run(job: Job, log: Log) -> Outcome:
    muxed = mux(job.project, job.work, logged(job.tools.ffmpeg, log))
    return said(f"{muxed.video.name} with AAC audio, captions, and a poster")


def output_file(job: Job) -> Path:
    return job.work / OUTPUT


def verify_inputs(job: Job) -> Material:
    project = job.project
    return {
        "output": digest(job.work / OUTPUT),
        "timeline": digest(job.work / TIMELINE),
        "voice": digest(job.work / STEMS / VOICE),
        "composition": tree(job.work / COMPOSITION),
        "format": project.format.model_dump(),
        "loudness": project.loudness.model_dump(),
        "verification": project.verification.model_dump(),
        "silence_dbfs": project.speech.silence_dbfs,
        "hyperframes": hyperframes.VERSION,
        "ffmpeg": job.ffmpeg_version,
    }


def verify_outputs(job: Job) -> list[Path]:
    return [job.work / VERIFICATION]


def verify_run(job: Job, log: Log) -> Outcome:
    tools = verify.Tools(logged(job.tools.ffmpeg, log), job.tools.ffprobe, job.tools.capture)
    findings = verify.verify(job.project, job.work, job.work / OUTPUT, tools)
    document = {
        "measured": findings.measured,
        "warnings": findings.warnings,
        "failures": findings.failures,
    }
    textfile.write(job.work / VERIFICATION, json.dumps(document, indent=2) + "\n")
    return Outcome(findings.measured, findings.warnings, findings.failures)


STAGES = (
    Stage("speak", project_file, speak_inputs, speak_outputs, speak_run),
    Stage("align", takes_folder, align_inputs, align_outputs, align_run),
    Stage("lip-sync", takes_folder, lipsync_inputs, lipsync_outputs, lipsync_run),
    Stage("timeline", manifest_file, timeline_inputs, timeline_outputs, timeline_run),
    Stage("compose", project_file, compose_inputs, compose_outputs, compose_run),
    Stage("mix", project_file, mix_inputs, mix_outputs, mix_run),
    Stage("render", composition_folder, render_inputs, render_outputs, render_run),
    Stage("mux", video_file, mux_inputs, mux_outputs, mux_run),
    Stage("verify", output_file, verify_inputs, verify_outputs, verify_run),
)
