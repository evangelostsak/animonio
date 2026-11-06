from __future__ import annotations

import http.client
import json
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from collections.abc import Mapping

    from animonio.spec.engines import Engine

SPEECH_PATH = "/v1/audio/speech"
JSON_HEADERS = {"Content-Type": "application/json"}
OK = 200


class SpeechError(Exception):
    pass


def reason(error: Exception) -> str:
    return getattr(error, "strerror", None) or str(error) or type(error).__name__


def synthesize(
    engine: Engine,
    model: str,
    voice: str,
    settings: Mapping[str, str | int | float | bool],
    text: str,
) -> bytes:
    url = urlsplit(engine.url)
    body = {**settings, "model": model, "voice": voice, "input": text, "response_format": "wav"}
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
                "POST",
                url.path.removesuffix("/") + SPEECH_PATH,
                body=json.dumps(body),
                headers=JSON_HEADERS,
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
