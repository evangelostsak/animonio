import json
import unittest

from animonio.generation.assistant.client import AssistantError, chat
from animonio.spec.engines import Assistant
from tests.unit.stages.speech.fakes import FakeEngine, Reply, always, closed_port

MODEL = "qwen3:4b"
MESSAGES = [
    {"role": "system", "content": "Answer with JSON."},
    {"role": "user", "content": "A red fox."},
]
SCHEMA = {"type": "object", "properties": {"name": {"type": "string"}}}
ANSWER = '{"name": "Max"}'


def answered(content: str) -> Reply:
    return Reply(200, json.dumps({"model": MODEL, "message": {"content": content}}).encode())


def ask(url: str, timeout: float = 5.0) -> str:
    engine = Assistant(url=url, model=MODEL, timeout=timeout, retries=0)
    return chat(engine, MESSAGES, SCHEMA, 7)


class ChatTest(unittest.TestCase):
    def test_the_conversation_is_posted_with_the_schema_and_the_seed(self) -> None:
        with FakeEngine(always(answered(ANSWER))) as fake:
            self.assertEqual(ask(fake.url), ANSWER)
        self.assertEqual(
            fake.requests,
            [
                (
                    "/api/chat",
                    {
                        "model": MODEL,
                        "messages": MESSAGES,
                        "format": SCHEMA,
                        "stream": False,
                        "think": True,
                        "keep_alive": 0,
                        "options": {"temperature": 0, "seed": 7},
                    },
                )
            ],
        )
        self.assertEqual(fake.content_types, ["application/json"])

    def test_the_base_url_path_prefixes_the_api_path(self) -> None:
        with FakeEngine(always(answered(ANSWER))) as fake:
            ask(f"{fake.url}/ollama/")
            ask(f"{fake.url}/ollama")
        self.assertEqual(
            [path for path, _ in fake.requests], ["/ollama/api/chat", "/ollama/api/chat"]
        )

    def test_an_unreachable_service_fails_with_the_reason(self) -> None:
        with self.assertRaises(AssistantError) as raised:
            ask(f"http://127.0.0.1:{closed_port()}")
        self.assertEqual(str(raised.exception), "cannot reach Ollama: Connection refused")

    def test_an_error_status_fails_with_the_error_of_ollama(self) -> None:
        for status, body, detail in (
            (404, b'{"error": "model \'qwen3:4b\' not found"}', "model 'qwen3:4b' not found"),
            (500, b"  bad \xff byte\n", "bad \N{REPLACEMENT CHARACTER} byte"),
        ):
            with self.subTest(detail=detail):
                with (
                    FakeEngine(always(Reply(status, body))) as fake,
                    self.assertRaises(AssistantError) as raised,
                ):
                    ask(fake.url)
                self.assertEqual(str(raised.exception), f"Ollama answered HTTP {status}: {detail}")

    def test_an_answer_cut_off_midway_fails(self) -> None:
        with (
            FakeEngine(always(Reply(200, b"{", missing=10))) as fake,
            self.assertRaises(AssistantError) as raised,
        ):
            ask(fake.url)
        self.assertEqual(
            str(raised.exception),
            "Ollama broke off the request: IncompleteRead(1 bytes read, 10 more expected)",
        )

    def test_a_service_slower_than_the_timeout_fails(self) -> None:
        with (
            FakeEngine(always(Reply(200, b"", delay=5.0))) as fake,
            self.assertRaises(AssistantError) as raised,
        ):
            ask(fake.url, timeout=0.05)
        self.assertEqual(str(raised.exception), "Ollama broke off the request: timed out")

    def test_an_answer_without_a_message_fails(self) -> None:
        for body in (b'{"done": true}', b"not json"):
            with self.subTest(body=body):
                with (
                    FakeEngine(always(Reply(200, body))) as fake,
                    self.assertRaises(AssistantError) as raised,
                ):
                    ask(fake.url)
                self.assertEqual(str(raised.exception), "Ollama answered without a message")
