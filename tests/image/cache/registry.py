import hashlib
import json
import ssl
import sys
from collections import Counter
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import ClassVar

MEDIA_TYPE = "application/vnd.oci.image.index.v1+json"
MANIFEST = json.dumps({"schemaVersion": 2, "mediaType": MEDIA_TYPE, "manifests": []}).encode()
FETCHED_ONCE = f"sha256:{hashlib.sha256(MANIFEST).hexdigest()}"
REFUSED_ONCE = f"sha256:{'0' * 64}"
TAG = "latest"


class Registry(BaseHTTPRequestHandler):
    asked: ClassVar[Counter[str]] = Counter()

    def respond(self) -> None:
        if "Authorization" not in self.headers:
            self.answer(HTTPStatus.UNAUTHORIZED, b"")
            return
        reference = self.path.rpartition("/")[2]
        self.asked[reference] += 1
        first = self.asked[reference] == 1
        if (reference == FETCHED_ONCE and not first) or (reference == REFUSED_ONCE and first):
            self.answer(HTTPStatus.TOO_MANY_REQUESTS, b"")
            return
        body = str(self.asked[reference]).encode() if reference == TAG else MANIFEST
        self.answer(HTTPStatus.OK, body)

    def answer(self, status: HTTPStatus, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", MEDIA_TYPE)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command == "GET":
            self.wfile.write(body)

    do_GET = respond  # noqa: N815
    do_HEAD = respond  # noqa: N815


def serve(certificate: str, key: str) -> None:
    server = ThreadingHTTPServer(("", 443), Registry)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificate, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    server.serve_forever()


if __name__ == "__main__":
    serve(*sys.argv[1:])
