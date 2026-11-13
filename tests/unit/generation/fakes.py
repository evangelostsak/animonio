from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import queue
import select
import socket
import struct
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, Any, Self, override
from urllib.parse import parse_qs, urlsplit

from tests.unit.stages.speech.fakes import form

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import TracebackType

PROMPT_ID = "5f2c1e6a-1111-4222-8333-944445555666"
HANDSHAKE_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
TEXT = 0x81
BINARY = 0x82
CLOSE = 0x88
DROP = "drop"
POLL = 0.01
HOLD = 1.0


def event(kind: str, prompt_id: str | None = PROMPT_ID, **data: Any) -> str:
    body = dict(data) if prompt_id is None else {**data, "prompt_id": prompt_id}
    return json.dumps({"type": kind, "data": body})


def succeeded(*events: str | bytes) -> list[str | bytes]:
    return [
        event("status", None, status={"exec_info": {"queue_remaining": 1}}),
        event("execution_start"),
        *events,
        event("executing", node=None),
        event("execution_success"),
    ]


def history(outputs: dict[str, Any], prompt_id: str = PROMPT_ID) -> bytes:
    return json.dumps({prompt_id: {"outputs": outputs, "status": {"completed": True}}}).encode()


def image(filename: str) -> dict[str, str]:
    return {"filename": filename, "subfolder": "", "type": "output"}


@contextlib.contextmanager
def silent_server() -> Iterator[str]:
    stopped = threading.Event()
    accepted: list[socket.socket] = []
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        server.settimeout(POLL)

        def accept() -> None:
            # Exception: hanging up after HOLD seconds makes a client without a timeout fail
            # with the wrong reason instead of waiting forever.
            deadline = time.monotonic() + HOLD
            while not stopped.is_set():
                with contextlib.suppress(TimeoutError):
                    accepted.append(server.accept()[0])
                if time.monotonic() > deadline:
                    for connection in accepted:
                        connection.close()

        thread = threading.Thread(target=accept)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.getsockname()[1]}"
        finally:
            stopped.set()
            thread.join()
            for connection in accepted:
                connection.close()


def frame(opcode: int, payload: bytes) -> bytes:
    size = len(payload)
    if size < 126:
        head = struct.pack("!BB", opcode, size)
    elif size < 1 << 16:
        head = struct.pack("!BBH", opcode, 126, size)
    else:
        head = struct.pack("!BBQ", opcode, 127, size)
    return head + payload


@dataclass(frozen=True)
class Reply:
    status: int
    body: bytes


def ok(body: dict[str, Any]) -> Reply:
    return Reply(200, json.dumps(body).encode())


@dataclass
class FakeComfyUI:
    events: list[str | bytes] = field(default_factory=succeeded)
    prompt: Reply = field(default_factory=lambda: ok({"prompt_id": PROMPT_ID, "number": 1}))
    histories: dict[str, Reply] = field(default_factory=dict)
    files: dict[str, bytes] = field(default_factory=dict)
    upload: Reply | None = None
    handshake: int = 101
    requests: list[tuple[str, str]] = field(default_factory=list)
    prompts: list[dict[str, Any]] = field(default_factory=list)
    uploads: list[dict[str, Any]] = field(default_factory=list)
    clients: list[str] = field(default_factory=list)
    stopped: threading.Event = field(default_factory=threading.Event)
    pending: queue.Queue[str | bytes] = field(default_factory=queue.Queue)

    def __post_init__(self) -> None:
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def reply(self, reply: Reply) -> None:
                self.send_response(reply.status)
                self.send_header("Content-Length", str(len(reply.body)))
                self.end_headers()
                self.wfile.write(reply.body)

            def do_GET(self) -> None:
                url = urlsplit(self.path)
                fake.requests.append(("GET", self.path))
                if url.path.endswith("/ws"):
                    self.stream(parse_qs(url.query)["clientId"][0])
                elif "/history/" in url.path:
                    prompt_id = url.path.rpartition("/")[2]
                    self.reply(fake.histories.get(prompt_id, Reply(200, b"{}")))
                elif url.path.endswith("/view"):
                    name = parse_qs(url.query)["filename"][0]
                    found = fake.files.get(name)
                    self.reply(
                        Reply(404, b"404: Not Found") if found is None else Reply(200, found)
                    )

            def do_POST(self) -> None:
                fake.requests.append(("POST", self.path))
                raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                if self.path.endswith("/prompt"):
                    fake.prompts.append(json.loads(raw))
                    if fake.prompt.status == 200:
                        for message in fake.events:
                            fake.pending.put(message)
                    self.reply(fake.prompt)
                elif self.path.endswith("/upload/image"):
                    disposition = raw.split(b"\r\n")[1].decode()
                    name = disposition.partition('filename="')[2].removesuffix('"')
                    fields = form(raw, self.headers["Content-Type"])
                    kind = self.headers["Content-Type"]
                    fake.uploads.append({**fields, "filename": name, "content_type": kind})
                    self.reply(fake.upload or ok({"name": name, "subfolder": "", "type": "input"}))
                else:
                    self.reply(ok({"cancelled": True}))

            def stream(self, client: str) -> None:
                fake.clients.append(client)
                self.close_connection = True
                if fake.handshake != 101:
                    self.reply(Reply(fake.handshake, b"no"))
                    return
                key = self.headers["Sec-WebSocket-Key"] + HANDSHAKE_GUID
                accept = base64.b64encode(hashlib.sha1(key.encode()).digest()).decode()  # noqa: S324
                self.send_response(101)
                self.send_header("Upgrade", "websocket")
                self.send_header("Connection", "Upgrade")
                self.send_header("Sec-WebSocket-Accept", accept)
                self.end_headers()
                self.wfile.flush()
                while not fake.stopped.is_set():
                    try:
                        message = fake.pending.get(timeout=POLL)
                    except queue.Empty:
                        if select.select([self.connection], [], [], 0)[0]:
                            self.wfile.write(frame(CLOSE, b""))
                            return
                        continue
                    if message == DROP:
                        self.wfile.write(frame(CLOSE, struct.pack("!H", 1011) + b"crashed"))
                        return
                    opcode = BINARY if isinstance(message, bytes) else TEXT
                    data = message if isinstance(message, bytes) else message.encode()
                    self.wfile.write(frame(opcode, data))
                    self.wfile.flush()

            @override
            def log_message(self, format: str, *args: Any) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, args=(POLL,))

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
        self.stopped.set()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
