from __future__ import annotations

import hashlib
import http.client
import json
import time
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode, urlsplit

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError
from websockets.exceptions import ConnectionClosed, WebSocketException
from websockets.sync.client import connect

from animonio.stages.speech.client import reason

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from websockets.sync.client import ClientConnection

    from animonio.spec.engines import Generation

OK = 200
BAD_REQUEST = 400
CONTENT_TYPE = "Content-Type"
JSON_HEADERS = {CONTENT_TYPE: "application/json"}
FILE_PART = f"{CONTENT_TYPE}: application/octet-stream"
UNKNOWN_KIND = "?"


class GenerationError(Exception):
    pass


@dataclass(frozen=True)
class Started:
    node: str
    kind: str


@dataclass(frozen=True)
class Stepped:
    node: str
    kind: str
    step: int
    steps: int


type Progress = Started | Stepped


@dataclass(frozen=True)
class Job:
    engine: Generation
    prompt_id: str
    graph: Mapping[str, Any]


class File(BaseModel):
    model_config = ConfigDict(frozen=True)

    filename: str
    subfolder: str
    type: str


class Saved(BaseModel):
    images: list[File]


class Entry(BaseModel):
    outputs: dict[str, dict[str, Any]]


class Queued(BaseModel):
    prompt_id: str


class Uploaded(BaseModel):
    name: str


class Event(BaseModel):
    type: str
    data: dict[str, Any]


class Executing(BaseModel):
    node: str | None


class Steps(BaseModel):
    node: str
    value: int
    max: int


class Stopped(BaseModel):
    node_id: str
    node_type: str


class Crashed(Stopped):
    exception_type: str
    exception_message: str


class Failure(BaseModel):
    message: str
    details: str


class NodeFailures(BaseModel):
    errors: list[Failure]
    class_type: str


class Refusal(BaseModel):
    error: Failure
    node_errors: dict[str, NodeFailures]


HISTORY = TypeAdapter(dict[str, Entry])


def base(engine: Generation) -> str:
    return urlsplit(engine.url).path.removesuffix("/")


def call(
    engine: Generation,
    method: str,
    path: str,
    body: bytes | None,
    headers: Mapping[str, str],
) -> tuple[int, bytes]:
    # Exception: http.client instead of urllib, because a proxy from the environment must never
    # carry requests to engines on the private network.
    connection = http.client.HTTPConnection(urlsplit(engine.url).netloc, timeout=engine.timeout)
    try:
        try:
            connection.connect()
        except OSError as error:
            message = f"cannot reach ComfyUI: {reason(error)}"
            raise GenerationError(message) from None
        try:
            connection.request(method, base(engine) + path, body=body, headers=headers)
            response = connection.getresponse()
            data = response.read()
        except (OSError, http.client.HTTPException) as error:
            message = f"ComfyUI broke off the request: {reason(error)}"
            raise GenerationError(message) from None
    finally:
        connection.close()
    return response.status, data


def detail(data: bytes) -> str:
    return data.decode(errors="replace").strip()


def answer(
    engine: Generation,
    method: str,
    path: str,
    body: bytes | None = None,
    headers: Mapping[str, str] | None = None,
) -> bytes:
    status, data = call(engine, method, path, body, headers or {})
    if status != OK:
        message = f"ComfyUI answered HTTP {status} to {path.partition('?')[0]}: {detail(data)}"
        raise GenerationError(message)
    return data


def read[T: BaseModel](model: type[T], data: bytes | str, what: str) -> T:
    try:
        return model.model_validate_json(data)
    except ValidationError:
        message = f"ComfyUI answered without {what}"
        raise GenerationError(message) from None


def check[T: BaseModel](model: type[T], data: Mapping[str, Any], what: str) -> T:
    try:
        return model.model_validate(data)
    except ValidationError:
        message = f"ComfyUI sent {what} without its fields"
        raise GenerationError(message) from None


def upload(engine: Generation, name: str, data: bytes) -> str:
    # Exception: the boundary is the image's own digest instead of a random one, so the request
    # is reproducible and the boundary cannot occur inside the image.
    boundary = hashlib.sha256(data).hexdigest()
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="image"; filename="{name}"\r\n'
        f"{FILE_PART}\r\n\r\n"
    )
    fields = "".join(
        f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="{field}"\r\n\r\n{value}'
        for field, value in (("type", "input"), ("overwrite", "true"))
    )
    body = b"".join([head.encode(), data, fields.encode(), f"\r\n--{boundary}--\r\n".encode()])
    headers = {CONTENT_TYPE: f"multipart/form-data; boundary={boundary}"}
    reply = answer(engine, "POST", "/upload/image", body, headers)
    return read(Uploaded, reply, "the name of the uploaded image").name


def refusal(data: bytes) -> str:
    try:
        refused = Refusal.model_validate_json(data)
    except ValidationError:
        return f"ComfyUI refused the workflow: {detail(data)}"
    reasons = [refused.error.message]
    for node, failures in refused.node_errors.items():
        for failure in failures.errors:
            said = f"{failure.message}: {failure.details}" if failure.details else failure.message
            reasons.append(f"node {node} ({failures.class_type}): {said}")
    return "ComfyUI refused the workflow: " + "; ".join(reasons)


def submit(engine: Generation, graph: Mapping[str, Any], client: str) -> str:
    body = json.dumps({"prompt": graph, "client_id": client}).encode()
    status, data = call(engine, "POST", "/prompt", body, JSON_HEADERS)
    if status == BAD_REQUEST:
        raise GenerationError(refusal(data))
    if status != OK:
        message = f"ComfyUI answered HTTP {status} to /prompt: {detail(data)}"
        raise GenerationError(message)
    return read(Queued, data, "a prompt id").prompt_id


def listen(engine: Generation, client: str) -> ClientConnection:
    url = urlsplit(engine.url)
    try:
        # Exception: proxy=None keeps a proxy from the environment off the private network, and
        # max_size=None admits ComfyUI's large preview frames instead of closing the stream on them.
        return connect(
            f"ws://{url.netloc}{base(engine)}/ws?clientId={client}",
            proxy=None,
            open_timeout=engine.timeout,
            max_size=None,
        )
    except (OSError, WebSocketException) as error:
        message = f"cannot reach ComfyUI: {reason(error)}"
        raise GenerationError(message) from None


def cancel(engine: Generation, prompt_id: str) -> None:
    try:
        call(engine, "POST", f"/api/jobs/{prompt_id}/cancel", None, {})
    except GenerationError:
        return


def kind(graph: Mapping[str, Any], node: str) -> str:
    found = graph.get(node)
    return UNKNOWN_KIND if found is None else str(found["class_type"])


def finished(event: Event, graph: Mapping[str, Any], progress: Callable[[Progress], None]) -> bool:
    if event.type == "executing":
        node = check(Executing, event.data, "an executing event").node
        if node is not None:
            progress(Started(node, kind(graph, node)))
    elif event.type == "progress":
        steps = check(Steps, event.data, "a progress event")
        progress(Stepped(steps.node, kind(graph, steps.node), steps.value, steps.max))
    elif event.type == "execution_error":
        crash = check(Crashed, event.data, "an error event")
        cause = f"{crash.exception_type}: {crash.exception_message.strip()}"
        message = f"node {crash.node_id} ({crash.node_type}) failed: {cause}"
        raise GenerationError(message)
    elif event.type == "execution_interrupted":
        stop = check(Stopped, event.data, "an interrupted event")
        message = f"ComfyUI interrupted the job at node {stop.node_id} ({stop.node_type})"
        raise GenerationError(message)
    return event.type == "execution_success"


def wait(
    connection: ClientConnection,
    job: Job,
    progress: Callable[[Progress], None],
    deadline: float,
) -> None:
    while True:
        try:
            message = connection.recv(timeout=max(deadline - time.monotonic(), 0))
        except TimeoutError:
            cancel(job.engine, job.prompt_id)
            reply = f"the job did not finish within {job.engine.timeout:g} s"
            raise GenerationError(reply) from None
        except ConnectionClosed as error:
            reply = f"ComfyUI closed the event stream: {reason(error)}"
            raise GenerationError(reply) from None
        if isinstance(message, bytes):
            continue
        event = read(Event, message, "a readable event")
        if event.data.get("prompt_id") == job.prompt_id and finished(event, job.graph, progress):
            return


def saved(engine: Generation, prompt_id: str) -> dict[str, list[File]]:
    try:
        history = HISTORY.validate_json(answer(engine, "GET", f"/history/{prompt_id}"))
    except ValidationError:
        message = "ComfyUI answered without a readable history"
        raise GenerationError(message) from None
    if prompt_id not in history:
        message = f"ComfyUI keeps no history of job {prompt_id}"
        raise GenerationError(message)
    return {
        node: check(Saved, output, f"the output of node {node}").images
        for node, output in history[prompt_id].outputs.items()
        if "images" in output
    }


def download(engine: Generation, file: File) -> bytes:
    query = urlencode({"filename": file.filename, "subfolder": file.subfolder, "type": file.type})
    return answer(engine, "GET", f"/view?{query}")


def run(
    engine: Generation, graph: Mapping[str, Any], progress: Callable[[Progress], None]
) -> dict[str, list[File]]:
    client = uuid.uuid4().hex
    deadline = time.monotonic() + engine.timeout
    with listen(engine, client) as connection:
        job = Job(engine, submit(engine, graph, client), graph)
        wait(connection, job, progress, deadline)
    return saved(engine, job.prompt_id)
