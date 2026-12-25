from __future__ import annotations

import http.client
import json
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from pydantic import BaseModel, ValidationError

from animonio.stages.speech.client import reason

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from animonio.spec.engines import Assistant

CHAT = "/api/chat"
OK = 200
JSON_HEADERS = {"Content-Type": "application/json"}
NO_MESSAGE = "Ollama answered without a message"


class AssistantError(Exception):
    pass


class Message(BaseModel):
    content: str


class Reply(BaseModel):
    message: Message


class Refusal(BaseModel):
    error: str


def refusal(data: bytes) -> str:
    try:
        return Refusal.model_validate_json(data).error
    except ValidationError:
        return data.decode(errors="replace").strip()


def chat(
    engine: Assistant,
    messages: Sequence[Mapping[str, str]],
    schema: Mapping[str, Any],
    seed: int,
) -> str:
    """Args:
    engine: the Ollama service and model that answer.
    messages: the conversation so far, the system prompt first.
    schema: the JSON Schema that constrains the answer.
    seed: the seed of the answer, which temperature 0 makes the only source of variation.

    Returns the content of the model's answer.
    """
    body = {
        "model": engine.model,
        "messages": list(messages),
        "format": schema,
        "stream": False,
        "think": True,
        # Exception: unloading the model after every answer keeps answers deterministic, because
        # an answer computed on the cached prompt of the one before can differ in a token.
        "keep_alive": 0,
        "options": {"temperature": 0, "seed": seed},
    }
    url = urlsplit(engine.url)
    # Exception: http.client instead of urllib, because a proxy from the environment must never
    # carry requests to engines on the private network.
    connection = http.client.HTTPConnection(url.netloc, timeout=engine.timeout)
    try:
        try:
            connection.connect()
        except OSError as error:
            message = f"cannot reach Ollama: {reason(error)}"
            raise AssistantError(message) from None
        try:
            connection.request(
                "POST",
                url.path.removesuffix("/") + CHAT,
                body=json.dumps(body).encode(),
                headers=JSON_HEADERS,
            )
            response = connection.getresponse()
            data = response.read()
        except (OSError, http.client.HTTPException) as error:
            message = f"Ollama broke off the request: {reason(error)}"
            raise AssistantError(message) from None
    finally:
        connection.close()
    if response.status != OK:
        message = f"Ollama answered HTTP {response.status}: {refusal(data)}"
        raise AssistantError(message)
    try:
        return Reply.model_validate_json(data).message.content
    except ValidationError:
        raise AssistantError(NO_MESSAGE) from None
