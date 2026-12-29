from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from animonio import __version__
from animonio.character.errors import CharacterError
from animonio.pipeline.cache import Stamp, contents, fresh, key, read_stamp, stamp_path, write_stamp
from animonio.pipeline.log import Log, log_path
from animonio.pipeline.report import SOURCES, Failure, Step, Summary, deliverables, write_report
from animonio.pipeline.stages import STAGES, Job, Outcome
from animonio.pipeline.validate import InvalidError, validate
from animonio.spec.problems import SpecError
from animonio.stages.audio.ffmpeg import FFmpegError
from animonio.stages.audio.sounds import MixError
from animonio.stages.compose.inputs import ComposeError
from animonio.stages.lipsync.rhubarb import LipSyncError
from animonio.stages.mux.mux import OUTPUT, MuxError
from animonio.stages.qa.probe import ProbeError
from animonio.stages.qa.verify import VerifyError
from animonio.stages.render.port import RenderError
from animonio.stages.speech.client import SpeechError
from animonio.stages.timeline.layout import TimelineError

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

    from animonio.pipeline.stages import Stage, Tools
    from animonio.pipeline.validate import Validated
    from animonio.stages.compose.inputs import Stores
    from animonio.stages.render.port import Progress

FIRST = "validate"
STAGE_NAMES = (FIRST, *(stage.name for stage in STAGES))
FAILURES = (
    SpecError,
    CharacterError,
    SpeechError,
    TimelineError,
    LipSyncError,
    ComposeError,
    MixError,
    FFmpegError,
    RenderError,
    MuxError,
    ProbeError,
    VerifyError,
    OSError,
)

type Clock = Callable[[], float]


@dataclass(frozen=True)
class Request:
    project: Path
    engines: Path
    stores: Stores
    work: Path
    output: Path
    start: str | None


@dataclass(frozen=True)
class Console:
    say: Callable[[str], None]
    warn: Callable[[str], None]
    progress: Progress


@dataclass
class Run:
    request: Request
    console: Console
    clock: Clock
    steps: list[Step] = field(default_factory=list)
    failure: Failure | None = None

    def fail(self, failure: Failure, started: float) -> None:
        self.failure = failure
        self.steps.append(Step(failure.stage, "failed", self.clock() - started, failure.log))

    def validated(self, tools: Tools) -> Validated | None:
        request, console = self.request, self.console
        path = log_path(request.work, FIRST)
        log, started = Log(path), self.clock()
        try:
            valid = validate(
                request.project,
                request.engines,
                request.stores,
                tools.ffprobe,
                tools.ffmpeg_version,
            )
        except InvalidError as error:
            for problem in error.problems:
                log.write(problem)
                console.warn(problem)
            console.warn(f"{request.project}: {FIRST} failed; log: {path}")
            self.fail(Failure(FIRST, request.project, str(error), path), started)
            return None
        except FFmpegError as error:
            log.write(str(error))
            log.write(error.output)
            console.warn(f"{request.project}: {FIRST} failed: {error}; log: {path}")
            self.fail(Failure(FIRST, request.project, str(error), path), started)
            return None
        log.write(f"ffmpeg {valid.ffmpeg_version}")
        console.say(f"{request.project}: {FIRST}: valid")
        self.steps.append(Step(FIRST, "ran", self.clock() - started, path))
        return valid

    def attempt(self, stage: Stage, job: Job, wanted: str, started: float) -> Outcome | None:
        path = log_path(job.work, stage.name)
        log = Log(path)
        log.write(f"{stage.name} {wanted}")
        try:
            outcome = stage.run(job, log)
        except FAILURES as error:
            subject = stage.subject(job)
            log.write(str(error))
            if isinstance(error, (FFmpegError, RenderError)):
                log.write(error.output)
            self.console.warn(f"{subject}: {stage.name} failed: {error}; log: {path}")
            self.fail(Failure(stage.name, subject, str(error), path), started)
            return None
        for line in outcome.summary:
            log.write(line)
        for warning in outcome.warnings:
            log.write(f"warning: {warning}")
        for failure in outcome.failures:
            log.write(f"failed: {failure}")
        return outcome

    def stage(self, stage: Stage, job: Job, *, forced: bool) -> Outcome | None:
        work, project, console = job.work, job.path, self.console
        started = self.clock()
        material = {"stage": stage.name, "animonio": __version__, "inputs": stage.inputs(job)}
        wanted, outputs = key(material), stage.outputs(job)
        stamp_file = stamp_path(work, stage.name)
        stamp = read_stamp(stamp_file)
        if stamp is not None and not forced and fresh(stamp, wanted, work, outputs):
            outcome = Outcome(tuple(stamp.summary), tuple(stamp.warnings), tuple(stamp.failures))
            console.say(f"{project}: {stage.name}: unchanged")
            status = "skipped"
        else:
            stamp_file.unlink(missing_ok=True)
            attempted = self.attempt(stage, job, wanted, started)
            if attempted is None:
                return None
            outcome = attempted
            write_stamp(
                stamp_file,
                Stamp(
                    key=wanted,
                    outputs=contents(work, outputs),
                    summary=list(outcome.summary),
                    warnings=list(outcome.warnings),
                    failures=list(outcome.failures),
                ),
            )
            for line in outcome.summary:
                console.say(f"{project}: {stage.name}: {line}")
            status = "ran"
        for warning in outcome.warnings:
            console.warn(f"{project}: {stage.name}: warning: {warning}")
        self.steps.append(
            Step(stage.name, status, self.clock() - started, log_path(work, stage.name))
        )
        return outcome

    def stages(self, job: Job, stages: Sequence[Stage]) -> Outcome | None:
        start = self.request.start
        forced = start == FIRST
        outcome = None
        for stage in stages:
            forced = forced or stage.name == start
            outcome = self.stage(stage, job, forced=forced)
            if outcome is None:
                return None
        return outcome


def deliver(work: Path, output: Path) -> dict[str, Path]:
    targets = deliverables(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    for name, target in targets.items():
        shutil.copyfile(work / SOURCES[name], target)
    return targets


def withdraw(output: Path) -> None:
    for target in deliverables(output).values():
        target.unlink(missing_ok=True)


def render_project(
    request: Request,
    tools: Tools,
    console: Console,
    clock: Clock,
    stages: Sequence[Stage],
) -> bool:
    """Args:
    request: the project, engines, characters and environments, work directory, output, and first
        forced stage.
    tools: runs FFmpeg, ffprobe, the renderer, and frame captures, and asks FFmpeg its version.
    console: receives every progress line, warning, and failure as it happens.
    clock: returns seconds from a monotonic clock, for the stage durations.
    stages: the stages after validate, in the order they run.

    Returns whether the video passed verification and was delivered next to its report.
    """
    request.work.mkdir(parents=True, exist_ok=True)
    run = Run(request, console, clock)
    started = clock()
    valid = run.validated(tools)
    verification = None
    if valid is not None:
        job = Job(
            valid.project,
            request.project,
            valid.engines,
            request.stores,
            valid.own_files,
            request.work,
            tools,
            valid.ffmpeg_version,
            console.progress,
        )
        verification = run.stages(job, stages)
    done = {step.name for step in run.steps}
    names = (FIRST, *(stage.name for stage in stages))
    steps = [
        *run.steps,
        *(Step(name, "not run", 0.0, None) for name in names if name not in done),
    ]
    failures = () if verification is None else verification.failures
    for failure in failures:
        console.warn(f"{request.work / OUTPUT}: verify failed: {failure}")
    succeeded = verification is not None and not failures
    if succeeded:
        delivered: dict[str, Path] | None = deliver(request.work, request.output)
    else:
        withdraw(request.output)
        delivered = None
    summary = Summary(
        request.project,
        request.work,
        clock() - started,
        tuple(steps),
        valid,
        verification,
        run.failure,
        delivered,
    )
    report = write_report(request.output, summary)
    if succeeded:
        console.say(f"{request.output}: verified; report {report}")
    elif failures:
        console.warn(
            f"{request.output}: not delivered, verification failed; "
            f"the video stays at {request.work / OUTPUT}; report {report}"
        )
    else:
        console.warn(f"{request.output}: not delivered; report {report}")
    return succeeded
