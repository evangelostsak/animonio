from __future__ import annotations

import io
import json
import re
import socket
import struct
import threading
import wave
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, Any, Self, override

from tests.unit.stages.audio.fakes import summary

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from types import TracebackType

    from animonio.stages.audio.loudness import Loudness

RATE = 24000


def pcm_wav(frames: bytes, rate: int, channels: int, width: int) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(channels)
        writer.setsampwidth(width)
        writer.setframerate(rate)
        writer.writeframes(frames)
    return buffer.getvalue()


def wav(samples: tuple[int, ...], rate: int = RATE) -> bytes:
    return pcm_wav(struct.pack(f"<{len(samples)}h", *samples), rate, 1, 2)


def streamed_wav(pcm: bytes) -> bytes:
    unknown = struct.pack("<I", 0xFFFFFFFF)
    fmt = struct.pack("<HHIIHH", 1, 1, RATE, RATE * 2, 2, 16)
    info = b"INFOISFT" + struct.pack("<I", 14) + b"Lavf61.7.100\x00\x00"
    return b"".join(
        (
            b"RIFF",
            unknown,
            b"WAVEfmt ",
            struct.pack("<I", len(fmt)),
            fmt,
            b"LIST",
            struct.pack("<I", len(info)),
            info,
            b"data",
            unknown,
            pcm,
        )
    )


def form(raw: bytes, kind: str) -> dict[str, Any]:
    boundary = kind.partition("boundary=")[2].encode()
    fields: dict[str, Any] = {}
    for part in raw.split(b"--" + boundary)[1:-1]:
        head, _, value = part.removeprefix(b"\r\n").removesuffix(b"\r\n").partition(b"\r\n\r\n")
        name = re.search(r'name="([^"]*)"', head.decode())
        fields[name[1] if name else ""] = value if b"filename=" in head else value.decode()
    return fields


def verbose(*words: tuple[str, float, float]) -> bytes:
    return json.dumps(
        {
            "text": "".join(word for word, _, _ in words),
            "words": [{"word": word, "start": start, "end": end} for word, start, end in words],
        }
    ).encode()


def closed_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
    return port


class Converter:
    def __init__(self, loudness: Loudness, samples: tuple[int, ...]) -> None:
        """Args:
        loudness: what every measurement finds.
        samples: what every converted recording holds, at 48 kHz.
        """
        self.loudness = loudness
        self.samples = samples
        self.calls: list[list[str]] = []

    def __call__(self, arguments: Sequence[str]) -> str:
        self.calls.append(list(arguments))
        if arguments[-1] == "-":
            return summary(self.loudness)
        Path(arguments[-1]).write_bytes(wav(self.samples, 48000))
        return ""


@dataclass(frozen=True)
class Reply:
    status: int
    body: bytes
    missing: int = 0
    delay: float = 0.0


def spoken(_request: dict[str, Any]) -> Reply:
    return Reply(200, wav((0, 900, -900, 0)))


def always(reply: Reply) -> Callable[[dict[str, Any]], Reply]:
    return lambda _request: reply


@dataclass
class FakeEngine:
    reply: Callable[[dict[str, Any]], Reply] = spoken
    requests: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    content_types: list[str | None] = field(default_factory=list)
    bodies: list[bytes] = field(default_factory=list)
    released: threading.Event = field(default_factory=threading.Event)

    def __post_init__(self) -> None:
        engine = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                kind = self.headers["Content-Type"]
                body = form(raw, kind) if kind.startswith("multipart/") else json.loads(raw)
                engine.requests.append((self.path, body))
                engine.content_types.append(kind)
                engine.bodies.append(raw)
                reply = engine.reply(body)
                if engine.released.wait(reply.delay):
                    return
                self.send_response(reply.status)
                self.send_header("Content-Length", str(len(reply.body) + reply.missing))
                self.end_headers()
                self.wfile.write(reply.body)

            @override
            def log_message(self, format: str, *args: Any) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.01,))

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def __enter__(self) -> Self:
        self.thread.start()
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.released.set()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
