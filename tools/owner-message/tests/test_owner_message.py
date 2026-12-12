import io
import json
import os
import subprocess
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator
from http.client import HTTPMessage, IncompleteRead
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from owner_message.cli import Application
from owner_message.files import CHAT_ID_FILE, TOKEN_FILE, SecretFiles
from owner_message.model import (
    MAX_MESSAGE_CHARS,
    Credentials,
    CredentialsError,
    Label,
    Message,
    RefusedInputError,
    SendError,
)
from owner_message.telegram import TelegramSender

TOKEN = "123456:FAKE-token_for-tests"
CHAT_ID = "-987654321"
TOOL_DIR = Path(__file__).resolve().parents[1]


class FakeApi(HTTPServer):
    """Local stand-in of the Bot API; keeps what it received."""

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), FakeHandler)
        self.requests: list[tuple[str, dict[str, list[str]]]] = []
        self.status = 200
        self.body = json.dumps({"ok": True}).encode()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_port}"


class FakeHandler(BaseHTTPRequestHandler):
    server: FakeApi

    def do_POST(self) -> None:  # noqa: N802
        form = self.rfile.read(int(self.headers["Content-Length"])).decode()
        self.server.requests.append((self.path, urllib.parse.parse_qs(form)))
        self.send_response(self.server.status)
        self.send_header("Content-Length", str(len(self.server.body)))
        self.end_headers()
        self.wfile.write(self.server.body)

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def api() -> Iterator[FakeApi]:
    server = FakeApi()
    thread = threading.Thread(target=server.serve_forever, args=(0.01,))
    thread.start()
    yield server
    server.shutdown()
    thread.join()
    server.server_close()


@pytest.fixture
def secrets_dir(tmp_path: Path) -> Path:
    (tmp_path / TOKEN_FILE).write_text(f"{TOKEN}\n")
    (tmp_path / CHAT_ID_FILE).write_text(f"{CHAT_ID}\n")
    return tmp_path


def run(environment: dict[str, str], secrets_dir: Path, api_url: str) -> tuple[int, str]:
    out = io.StringIO()
    application = Application(environment, SecretFiles(secrets_dir), TelegramSender(api_url), out, out)
    return application.run(), out.getvalue()


def environment(label: str = "Пауза", text: str = "test") -> dict[str, str]:
    return {"OWNER_MESSAGE_LABEL": label, "OWNER_MESSAGE_TEXT": text}


def assert_no_secret(output: str) -> None:
    assert TOKEN not in output
    assert CHAT_ID not in output


@pytest.mark.parametrize("label", ["Решение", "Прерывание", "Пауза"])
def test_each_label_is_sent_as_label_and_text(label: str, api: FakeApi, secrets_dir: Path) -> None:
    code, output = run(environment(label, "a & b = c"), secrets_dir, api.url)

    assert code == 0
    assert output == f"owner-message: sent [{label}]\n"
    assert api.requests == [
        (f"/bot{TOKEN}/sendMessage", {"chat_id": [CHAT_ID], "text": [f"[{label}] a & b = c"]})
    ]


@pytest.mark.parametrize(
    ("label", "text"),
    [
        ("Итог", "x"),
        ("", "x"),
        ("Пауза", ""),
        ("Пауза", "  "),
        ("Пауза", "x" * MAX_MESSAGE_CHARS),
        # What os.environ gives for bytes that are not UTF-8.
        ("Пауза", "bad \udcff byte"),
    ],
)
def test_bad_input_is_refused_and_nothing_is_sent(
    label: str, text: str, api: FakeApi, secrets_dir: Path
) -> None:
    code, output = run(environment(label, text), secrets_dir, api.url)

    assert code == 2
    assert "refused" in output
    assert api.requests == []


@pytest.mark.parametrize(
    ("status", "body", "cause"),
    [
        (401, {"ok": False, "description": "Unauthorized"}, "HTTP 401: Unauthorized"),
        (400, {"ok": False, "description": f"chat {CHAT_ID} of {TOKEN}"}, "chat <hidden> of <hidden>"),
        (502, "gateway", "HTTP 502: unreadable answer"),
        (200, {"ok": False}, "the Bot API refused: no description"),
        (200, [1], "the Bot API refused: unreadable answer"),
    ],
)
def test_a_failed_send_names_the_cause_once_without_the_token(
    status: int, body: object, cause: str, api: FakeApi, secrets_dir: Path
) -> None:
    api.status = status
    api.body = json.dumps(body).encode()

    code, output = run(environment(), secrets_dir, api.url)

    assert code == 1
    assert cause in output
    assert len(api.requests) == 1
    assert_no_secret(output)


@pytest.mark.parametrize("failure", [ConnectionResetError(), IncompleteRead(b"")])
def test_an_error_answer_that_is_cut_off_is_one_line_without_the_token(
    failure: Exception, secrets_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class CutOffBody(io.BytesIO):
        def read(self, size: int | None = -1) -> bytes:
            raise failure

    def refuse(request: urllib.request.Request, timeout: float) -> None:
        raise urllib.error.HTTPError(request.full_url, 502, "Bad Gateway", HTTPMessage(), CutOffBody())

    monkeypatch.setattr(urllib.request, "urlopen", refuse)

    code, output = run(environment(), secrets_dir, "http://127.0.0.1:1")

    assert code == 1
    assert output == f"owner-message: not sent: HTTP 502: the answer was cut off: {type(failure).__name__}\n"
    assert_no_secret(output)


def test_a_short_chat_id_does_not_change_the_status_code(api: FakeApi, secrets_dir: Path) -> None:
    (secrets_dir / CHAT_ID_FILE).write_text("1")
    api.status = 401
    api.body = json.dumps({"ok": False, "description": "Unauthorized"}).encode()

    _, output = run(environment(), secrets_dir, api.url)

    assert "HTTP 401: Unauthorized" in output


def test_an_unreachable_api_is_reported_without_the_token(secrets_dir: Path) -> None:
    code, output = run(environment(), secrets_dir, "http://127.0.0.1:1")

    assert code == 1
    assert "cannot reach the Bot API" in output
    assert_no_secret(output)


def test_an_error_that_carries_the_address_is_not_printed(secrets_dir: Path) -> None:
    code, output = run(environment(), secrets_dir, "nonsense")

    assert code == 1
    assert "the request failed: ValueError" in output
    assert_no_secret(output)


@pytest.mark.parametrize(
    ("name", "content", "cause"),
    [
        (TOKEN_FILE, None, "cannot read"),
        (CHAT_ID_FILE, "", "is empty"),
        (TOKEN_FILE, "abc/../def", "the token has characters"),
        (CHAT_ID_FILE, "not a chat", "the chat id is neither"),
    ],
)
def test_unusable_credentials_end_before_any_request(
    name: str, content: str | None, cause: str, api: FakeApi, secrets_dir: Path
) -> None:
    (secrets_dir / name).unlink()
    if content is not None:
        (secrets_dir / name).write_text(content)

    code, output = run(environment(), secrets_dir, api.url)

    assert code == 3
    assert cause in output
    assert api.requests == []
    assert_no_secret(output)


def test_a_binary_secret_file_is_refused(secrets_dir: Path) -> None:
    (secrets_dir / TOKEN_FILE).write_bytes(b"\xff\xfe")

    with pytest.raises(CredentialsError, match="not a text file"):
        SecretFiles(secrets_dir).load()


def test_credentials_are_not_shown_by_repr() -> None:
    assert_no_secret(repr(Credentials(TOKEN, CHAT_ID)))


def test_message_parse_and_rendering() -> None:
    assert Message.parse("Пауза", "x") == Message(Label.PAUSE, "x")
    assert Message.parse("Решение", "x").rendered() == "[Решение] x"
    with pytest.raises(RefusedInputError):
        Message.parse("pause", "x")


def test_sender_raises_without_a_chained_cause(secrets_dir: Path) -> None:
    with pytest.raises(SendError) as raised:
        TelegramSender("http://127.0.0.1:1").send(Message(Label.PAUSE, "x"), SecretFiles(secrets_dir).load())

    assert raised.value.__suppress_context__


def test_the_process_leaks_the_token_neither_in_output_nor_in_arguments(secrets_dir: Path) -> None:
    command = [sys.executable, "-m", "owner_message"]
    # The proxy is a closed local port: the real address is used and nothing leaves the host.
    process_environment = {
        "PATH": os.environ["PATH"],
        "PYTHONPATH": str(TOOL_DIR),
        "https_proxy": "http://127.0.0.1:1",
        "OWNER_MESSAGE_SECRETS_DIR": str(secrets_dir),
        **environment(),
    }

    result = subprocess.run(command, env=process_environment, capture_output=True, text=True, timeout=60)

    assert result.returncode == 1
    assert "not sent" in result.stderr
    assert_no_secret(result.stdout + result.stderr)
    assert_no_secret(" ".join(command))
    assert_no_secret(" ".join(process_environment.values()))
