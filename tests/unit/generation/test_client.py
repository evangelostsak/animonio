import hashlib
import json
import os
import re
import socket
import threading
import time
import unittest
from typing import Any
from unittest import mock

from animonio.generation.client import (
    File,
    GenerationError,
    Progress,
    Started,
    Stepped,
    cancel,
    download,
    run,
    upload,
)
from animonio.spec.engines import Generation
from tests.unit.generation.fakes import (
    DROP,
    PROMPT_ID,
    FakeComfyUI,
    Reply,
    event,
    history,
    image,
    ok,
    silent_server,
    succeeded,
)
from tests.unit.stages.speech.fakes import closed_port

GRAPH: dict[str, Any] = {
    "4": {"class_type": "CLIPTextEncode", "inputs": {"text": "a fox"}},
    "11": {"class_type": "SamplerCustomAdvanced", "inputs": {}},
    "13": {"class_type": "SaveImage", "inputs": {"filename_prefix": "fox"}},
}
SAVED = {"13": {"images": [image("fox_00001_.png"), image("fox_00002_.png")]}}


def engine(url: str, timeout: float = 5.0) -> Generation:
    return Generation(url=url, timeout=timeout)


def generate(fake: FakeComfyUI, url: str | None = None, timeout: float = 5.0) -> list[Progress]:
    reported: list[Progress] = []
    run(engine(url or fake.url, timeout), GRAPH, reported.append)
    return reported


def failure(fake: FakeComfyUI, timeout: float = 5.0) -> str:
    with fake, unittest.TestCase().assertRaises(GenerationError) as raised:
        generate(fake, timeout=timeout)
    return str(raised.exception)


def refused(body: dict[str, Any] | bytes) -> str:
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    return failure(FakeComfyUI(prompt=Reply(400, data)))


def broken_server() -> tuple[socket.socket, threading.Thread]:
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()

    def hang_up() -> None:
        connection, _ = server.accept()
        connection.recv(65536)
        connection.close()

    thread = threading.Thread(target=hang_up)
    thread.start()
    return server, thread


class RunTest(unittest.TestCase):
    def test_a_workflow_runs_and_reports_every_node_and_step(self) -> None:
        fake = FakeComfyUI(
            events=succeeded(
                event("executing", node="4"),
                event("executing", prompt_id="other", node="9"),
                b"\x00\x00\x00\x01preview",
                event("executing", node="11"),
                event("progress", node="11", value=1, max=4),
                event("progress", node="11", value=4, max=4),
                event("executing", node="13"),
            ),
            histories={PROMPT_ID: Reply(200, history(SAVED))},
        )
        reported: list[Progress] = []
        with fake:
            saved = run(engine(fake.url), GRAPH, reported.append)
        self.assertEqual(
            reported,
            [
                Started("4", "CLIPTextEncode"),
                Started("11", "SamplerCustomAdvanced"),
                Stepped("11", "SamplerCustomAdvanced", 1, 4),
                Stepped("11", "SamplerCustomAdvanced", 4, 4),
                Started("13", "SaveImage"),
            ],
        )
        self.assertEqual(
            saved,
            {
                "13": [
                    File(filename="fox_00001_.png", subfolder="", type="output"),
                    File(filename="fox_00002_.png", subfolder="", type="output"),
                ]
            },
        )
        (client,) = fake.clients
        self.assertRegex(client, r"^[0-9a-f]{32}$")
        self.assertEqual(fake.prompts, [{"prompt": GRAPH, "client_id": client}])
        self.assertEqual(
            fake.requests,
            [
                ("GET", f"/ws?clientId={client}"),
                ("POST", "/prompt"),
                ("GET", f"/history/{PROMPT_ID}"),
            ],
        )

    def test_every_run_listens_as_a_new_client(self) -> None:
        fake = FakeComfyUI(histories={PROMPT_ID: Reply(200, history(SAVED))})
        with fake:
            generate(fake)
            generate(fake)
        self.assertEqual(len(set(fake.clients)), 2)

    def test_the_base_url_path_prefixes_every_path(self) -> None:
        fake = FakeComfyUI(histories={PROMPT_ID: Reply(200, history(SAVED))})
        with fake:
            generate(fake, f"{fake.url}/comfy/")
            generate(fake, f"{fake.url}/comfy")
        paths = [re.sub(r"clientId=\w+", "clientId=x", path) for _, path in fake.requests]
        self.assertEqual(
            paths,
            ["/comfy/ws?clientId=x", "/comfy/prompt", f"/comfy/history/{PROMPT_ID}"] * 2,
        )

    def test_nodes_missing_from_the_graph_are_reported_with_an_unknown_kind(self) -> None:
        fake = FakeComfyUI(
            events=succeeded(event("executing", node="75:3")),
            histories={PROMPT_ID: Reply(200, history(SAVED))},
        )
        with fake:
            self.assertEqual(generate(fake), [Started("75:3", "?")])

    def test_large_preview_frames_do_not_close_the_event_stream(self) -> None:
        preview = b"\x00\x00\x00\x01" + bytes(2 * 1024 * 1024)
        fake = FakeComfyUI(
            events=succeeded(preview, event("executing", node="13")),
            histories={PROMPT_ID: Reply(200, history(SAVED))},
        )
        with fake:
            self.assertEqual(generate(fake), [Started("13", "SaveImage")])

    def test_proxies_from_the_environment_are_never_used(self) -> None:
        dead = f"http://127.0.0.1:{closed_port()}"
        names = ("http_proxy", "https_proxy", "all_proxy", "HTTP_PROXY", "HTTPS_PROXY")
        proxies = dict.fromkeys(names, dead)
        fake = FakeComfyUI(histories={PROMPT_ID: Reply(200, history(SAVED))})
        with (
            fake,
            mock.patch.dict(os.environ, {**proxies, "no_proxy": "", "NO_PROXY": ""}),
        ):
            self.assertEqual(generate(fake), [])

    def test_outputs_without_images_are_left_out(self) -> None:
        outputs = {**SAVED, "20": {"text": ["done"]}}
        fake = FakeComfyUI(histories={PROMPT_ID: Reply(200, history(outputs))})
        reported: list[Progress] = []
        with fake:
            self.assertEqual(sorted(run(engine(fake.url), GRAPH, reported.append)), ["13"])


class RefusalTest(unittest.TestCase):
    def test_a_refused_workflow_names_every_failing_node(self) -> None:
        body = {
            "error": {
                "type": "prompt_outputs_failed_validation",
                "message": "Prompt outputs failed validation",
                "details": "",
                "extra_info": {},
            },
            "node_errors": {
                "1": {
                    "errors": [
                        {
                            "type": "value_not_in_list",
                            "message": "Value not in list",
                            "details": "unet_name: 'flux.safetensors' not in []",
                            "extra_info": {},
                        },
                        {"type": "x", "message": "Required input is missing", "details": ""},
                    ],
                    "dependent_outputs": ["13"],
                    "class_type": "UNETLoader",
                }
            },
        }
        self.assertEqual(
            refused(body),
            "ComfyUI refused the workflow: Prompt outputs failed validation; "
            "node 1 (UNETLoader): Value not in list: unet_name: 'flux.safetensors' not in []; "
            "node 1 (UNETLoader): Required input is missing",
        )

    def test_a_refusal_without_node_errors_names_the_reason(self) -> None:
        body = {
            "error": {"type": "no_prompt", "message": "No prompt provided", "details": "x"},
            "node_errors": {},
        }
        self.assertEqual(refused(body), "ComfyUI refused the workflow: No prompt provided")

    def test_an_unreadable_refusal_is_quoted(self) -> None:
        self.assertEqual(refused(b" bad request \n"), "ComfyUI refused the workflow: bad request")

    def test_other_errors_name_the_status(self) -> None:
        self.assertEqual(
            failure(FakeComfyUI(prompt=Reply(500, b"Internal Server Error\n"))),
            "ComfyUI answered HTTP 500 to /prompt: Internal Server Error",
        )

    def test_an_answer_without_a_prompt_id_fails(self) -> None:
        self.assertEqual(
            failure(FakeComfyUI(prompt=ok({"number": 1}))),
            "ComfyUI answered without a prompt id",
        )


class FailureTest(unittest.TestCase):
    def test_a_failing_node_fails_with_comfyuis_error_message(self) -> None:
        crash = event(
            "execution_error",
            node_id="1",
            node_type="LoadImage",
            executed=[],
            exception_type="PIL.UnidentifiedImageError",
            exception_message="cannot identify image file '/opt/comfyui/input/x.png'\n",
            traceback=["..."],
        )
        self.assertEqual(
            failure(FakeComfyUI(events=[event("executing", node="1"), crash])),
            "node 1 (LoadImage) failed: PIL.UnidentifiedImageError: "
            "cannot identify image file '/opt/comfyui/input/x.png'",
        )

    def test_an_interrupted_job_names_the_node(self) -> None:
        stop = event("execution_interrupted", node_id="11", node_type="SamplerCustomAdvanced")
        self.assertEqual(
            failure(FakeComfyUI(events=[stop])),
            "ComfyUI interrupted the job at node 11 (SamplerCustomAdvanced)",
        )

    def test_a_job_that_runs_past_the_timeout_is_cancelled(self) -> None:
        fake = FakeComfyUI(events=[event("executing", node="4")])
        started = time.monotonic()
        self.assertEqual(failure(fake, timeout=0.2), "the job did not finish within 0.2 s")
        self.assertLess(time.monotonic() - started, 0.9)
        self.assertEqual(fake.requests[-1], ("POST", f"/api/jobs/{PROMPT_ID}/cancel"))

    def test_a_dropped_event_stream_fails(self) -> None:
        message = failure(FakeComfyUI(events=[event("executing", node="4"), DROP]))
        self.assertRegex(message, r"^ComfyUI closed the event stream: received 1011 .*crashed")

    def test_an_unreadable_event_fails(self) -> None:
        self.assertEqual(
            failure(FakeComfyUI(events=["not json"])), "ComfyUI answered without a readable event"
        )

    def test_events_without_their_fields_fail(self) -> None:
        for kind, what in (
            ("executing", "an executing event"),
            ("progress", "a progress event"),
            ("execution_error", "an error event"),
            ("execution_interrupted", "an interrupted event"),
        ):
            with self.subTest(kind=kind):
                self.assertEqual(
                    failure(FakeComfyUI(events=[event(kind)])),
                    f"ComfyUI sent {what} without its fields",
                )

    def test_an_unreachable_service_fails_with_the_reason(self) -> None:
        with self.assertRaises(GenerationError) as raised:
            run(engine(f"http://127.0.0.1:{closed_port()}"), GRAPH, print)
        self.assertEqual(str(raised.exception), "cannot reach ComfyUI: Connection refused")

    def test_a_refused_event_stream_fails(self) -> None:
        self.assertEqual(
            failure(FakeComfyUI(handshake=403)),
            "cannot reach ComfyUI: server rejected WebSocket connection: HTTP 403",
        )

    def test_a_silent_event_stream_fails_within_the_timeout(self) -> None:
        started = time.monotonic()
        with silent_server() as url, self.assertRaises(GenerationError) as raised:
            run(engine(url, timeout=0.2), GRAPH, print)
        self.assertLess(time.monotonic() - started, 0.9)
        self.assertRegex(str(raised.exception), r"^cannot reach ComfyUI: timed out")


class HistoryTest(unittest.TestCase):
    def test_a_job_missing_from_the_history_fails(self) -> None:
        self.assertEqual(failure(FakeComfyUI()), f"ComfyUI keeps no history of job {PROMPT_ID}")

    def test_an_unreadable_history_fails(self) -> None:
        for body in (b"[]", json.dumps({PROMPT_ID: {"status": {}}}).encode()):
            with self.subTest(body=body):
                fake = FakeComfyUI(histories={PROMPT_ID: Reply(200, body)})
                self.assertEqual(failure(fake), "ComfyUI answered without a readable history")

    def test_unreadable_images_name_the_node(self) -> None:
        fake = FakeComfyUI(
            histories={PROMPT_ID: Reply(200, history({"13": {"images": [{"name": "x"}]}}))}
        )
        self.assertEqual(failure(fake), "ComfyUI sent the output of node 13 without its fields")

    def test_a_history_error_names_the_status(self) -> None:
        fake = FakeComfyUI(histories={PROMPT_ID: Reply(503, b"busy")})
        self.assertEqual(failure(fake), f"ComfyUI answered HTTP 503 to /history/{PROMPT_ID}: busy")


class UploadTest(unittest.TestCase):
    def test_an_image_is_uploaded_as_an_input_that_may_be_replaced(self) -> None:
        with FakeComfyUI() as fake:
            self.assertEqual(upload(engine(fake.url), "ab12.png", b"\x89PNG data"), "ab12.png")
        self.assertEqual(fake.requests, [("POST", "/upload/image")])
        boundary = hashlib.sha256(b"\x89PNG data").hexdigest()
        self.assertEqual(
            fake.uploads,
            [
                {
                    "image": b"\x89PNG data",
                    "filename": "ab12.png",
                    "type": "input",
                    "overwrite": "true",
                    "content_type": f"multipart/form-data; boundary={boundary}",
                }
            ],
        )

    def test_the_stored_name_comes_from_comfyui(self) -> None:
        with FakeComfyUI(upload=ok({"name": "ab12 (1).png"})) as fake:
            self.assertEqual(upload(engine(fake.url), "ab12.png", b"data"), "ab12 (1).png")

    def test_a_failed_upload_names_the_reason(self) -> None:
        with (
            FakeComfyUI(upload=Reply(500, b"\xffdisk full \n")) as fake,
            self.assertRaises(GenerationError) as raised,
        ):
            upload(engine(fake.url), "ab12.png", b"data")
        self.assertEqual(
            str(raised.exception), "ComfyUI answered HTTP 500 to /upload/image: �disk full"
        )
        with (
            FakeComfyUI(upload=ok({"subfolder": ""})) as fake,
            self.assertRaises(GenerationError) as raised,
        ):
            upload(engine(fake.url), "ab12.png", b"data")
        self.assertEqual(
            str(raised.exception), "ComfyUI answered without the name of the uploaded image"
        )


class DownloadTest(unittest.TestCase):
    def test_a_saved_image_is_downloaded_by_its_name_folder_and_type(self) -> None:
        saved = File(filename="fox 1.png", subfolder="a/b", type="output")
        with FakeComfyUI(files={"fox 1.png": b"\x89PNG"}) as fake:
            self.assertEqual(download(engine(fake.url), saved), b"\x89PNG")
        self.assertEqual(
            fake.requests, [("GET", "/view?filename=fox+1.png&subfolder=a%2Fb&type=output")]
        )

    def test_a_missing_image_names_the_status_without_the_query(self) -> None:
        with FakeComfyUI() as fake, self.assertRaises(GenerationError) as raised:
            download(engine(fake.url), File(filename="x.png", subfolder="", type="output"))
        self.assertEqual(
            str(raised.exception), "ComfyUI answered HTTP 404 to /view: 404: Not Found"
        )

    def test_an_unreachable_service_fails_with_the_reason(self) -> None:
        with self.assertRaises(GenerationError) as raised:
            download(
                engine(f"http://127.0.0.1:{closed_port()}"),
                File(filename="x.png", subfolder="", type="output"),
            )
        self.assertEqual(str(raised.exception), "cannot reach ComfyUI: Connection refused")

    def test_a_silent_service_fails_within_the_timeout(self) -> None:
        started = time.monotonic()
        with silent_server() as url, self.assertRaises(GenerationError) as raised:
            download(engine(url, 0.2), File(filename="x.png", subfolder="", type="output"))
        self.assertLess(time.monotonic() - started, 0.9)
        self.assertEqual(str(raised.exception), "ComfyUI broke off the request: timed out")

    def test_a_connection_closed_before_the_answer_fails(self) -> None:
        server, thread = broken_server()
        url = f"http://127.0.0.1:{server.getsockname()[1]}"
        with server, self.assertRaises(GenerationError) as raised:
            download(engine(url), File(filename="x.png", subfolder="", type="output"))
        thread.join()
        self.assertEqual(
            str(raised.exception),
            "ComfyUI broke off the request: Remote end closed connection without response",
        )


class CancelTest(unittest.TestCase):
    def test_cancelling_an_unreachable_service_is_quiet(self) -> None:
        cancel(engine(f"http://127.0.0.1:{closed_port()}"), PROMPT_ID)
