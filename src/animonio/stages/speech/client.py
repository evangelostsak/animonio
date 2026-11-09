from __future__ import annotations

import hashlib
import http.client
import json
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, ValidationError

if TYPE_CHECKING:
    from collections.abc import Mapping

    from animonio.spec.engines import Engine

SPEECH_PATH = "/v1/audio/speech"
TRANSCRIPTION_PATH = "/v1/audio/transcriptions"
CONTENT_TYPE = "Content-Type"
JSON_HEADERS = {CONTENT_TYPE: "application/json"}
OK = 200


class SpeechError(Exception):
    pass


class Heard(BaseModel):
    model_config = ConfigDict(frozen=True)

    word: str
    start: float
    end: float


class Verbose(BaseModel):
    words: list[Heard]


def reason(error: Exception) -> str:
    return getattr(error, "strerror", None) or str(error) or type(error).__name__


def post(engine: Engine, path: str, body: bytes, headers: Mapping[str, str]) -> bytes:
    url = urlsplit(engine.url)
    # Exception: http.client instead of urllib, because a proxy from the environment must never
    # carry requests to engines on the private network.
    connection = http.client.HTTPConnection(url.netloc, timeout=engine.timeout)
    try:
        try:
            connection.connect()
        except OSError as error:
            message = f"cannot reach the engine: {reason(error)}"
            raise SpeechError(message) from None
        try:
            connection.request(
                "POST", url.path.removesuffix("/") + path, body=body, headers=headers
            )
            response = connection.getresponse()
            data = response.read()
        except (OSError, http.client.HTTPException) as error:
            message = f"the engine broke off the take: {reason(error)}"
            raise SpeechError(message) from None
    finally:
        connection.close()
    if response.status != OK:
        detail = data.decode(errors="replace").strip()
        message = f"the engine answered HTTP {response.status}: {detail}"
        raise SpeechError(message)
    return data


def synthesize(
    engine: Engine,
    model: str,
    voice: str,
    settings: Mapping[str, str | int | float | bool],
    text: str,
) -> bytes:
    body = {**settings, "model": model, "voice": voice, "input": text, "response_format": "wav"}
    return post(engine, SPEECH_PATH, json.dumps(body).encode(), JSON_HEADERS)


def transcribe(engine: Engine, model: str, language: str | None, take: bytes) -> bytes:
    # Exception: the boundary is the take's own digest instead of a random one, so the request
    # is reproducible and the boundary cannot occur inside the take.
    boundary = hashlib.sha256(take).hexdigest()
    fields = {
        "model": model,
        "response_format": "verbose_json",
        "timestamp_granularities[]": "word",
    }
    if language is not None:
        fields["language"] = language
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, value in fields.items()
    ]
    file_head = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="take.wav"\r\n'
        "Content-Type: audio/wav\r\n\r\n"
    )
    body = b"".join([*parts, file_head.encode(), take, f"\r\n--{boundary}--\r\n".encode()])
    headers = {CONTENT_TYPE: f"multipart/form-data; boundary={boundary}"}
    return post(engine, TRANSCRIPTION_PATH, body, headers)


def heard(data: bytes) -> list[Heard]:
    try:
        return Verbose.model_validate_json(data).words
    except ValidationError:
        message = "the engine answered without word timestamps"
        raise SpeechError(message) from None
