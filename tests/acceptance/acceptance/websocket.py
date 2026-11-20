"""WebSocket client of /ws that validates every frame in both directions."""

from __future__ import annotations

import json
import time
from contextlib import ExitStack
from dataclasses import dataclass
from types import TracebackType

from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.sync.client import ClientConnection, connect

from acceptance.account import ThrowawayAccount
from acceptance.contracts import ContractKind, ContractValidator, ContractViolationError
from acceptance.jsontypes import JsonObject
from acceptance.rest import GatewayApi

OPEN_TIMEOUT_S = 10.0
PONG_TIMEOUT_S = 5.0
RECEIVE_SLICE_S = 0.5


@dataclass(frozen=True)
class Frame:
    """A validated server frame and the moment it arrived."""

    received_at: float
    message: JsonObject
    received_wall: float = 0.0

    @property
    def type(self) -> str:
        """The frame type, for example candle or error."""
        return str(self.message["type"])


class WebSocketSession:
    """One connection to /ws."""

    def __init__(
        self, url: str, validator: ContractValidator, source: str = "ws:client", cookie: str | None = None
    ) -> None:
        """Connect to url when entered; source labels the ledger; cookie is a ta_session value."""
        self._url = url
        self._validator = validator
        self._cookie = cookie if cookie is not None else self._log_in(url)
        self._source = source
        self._connection: ClientConnection | None = None
        self._exit_stack = ExitStack()

    def __enter__(self) -> WebSocketSession:
        """Open the connection."""
        self._connection = self._exit_stack.enter_context(
            connect(self._url, open_timeout=OPEN_TIMEOUT_S, additional_headers=self._headers())
        )
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the connection."""
        self._exit_stack.close()

    def _log_in(self, url: str) -> str:
        """The harness logs in with the throwaway account when the caller brings no session (AC-I2-17)."""
        base = url.replace("ws", "http", 1).removesuffix("/ws")
        reply = GatewayApi(base, self._validator, "rest:ws-login").login(ThrowawayAccount.from_environment())
        assert reply.status_code == 200, f"the harness could not log in: {reply.body}"
        return GatewayApi.cookie_value(reply.set_cookie)

    def _headers(self) -> dict[str, str]:
        return {"Cookie": f"ta_session={self._cookie}"} if self._cookie else {}

    def subscribe(self, channel: str, instrument: str | None = None, timeframe: str | None = None) -> None:
        """Send a valid subscribe frame (the runs channel has neither instrument nor timeframe)."""
        subscription = {"channel": channel}
        if instrument is not None:
            subscription["instrument"] = instrument
        if timeframe is not None:
            subscription["timeframe"] = timeframe
        message = {"action": "subscribe", "subscription": subscription}
        self._validator.validate(ContractKind.WS_CLIENT_MESSAGE, message, self._source)
        self._send_text(json.dumps(message))

    def send_unvalidated(self, text: str) -> None:
        """Send a frame that is invalid on purpose."""
        self._send_text(text)

    def wait_closed(self, timeout_s: float) -> int | None:
        """Read (and validate) frames until the server closes; the close code, or None after timeout_s."""
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            try:
                self.receive(min(RECEIVE_SLICE_S, deadline - time.monotonic()))
            except ConnectionClosed as closed:
                return closed.rcvd.code if closed.rcvd else None
        return None

    def receive(self, timeout_s: float) -> Frame | None:
        """Next server frame, validated; None when nothing arrives within timeout_s."""
        try:
            text = self._open_connection().recv(timeout=timeout_s)
        except TimeoutError:
            return None
        arrived = time.monotonic()
        arrived_wall = time.time()
        try:
            message: JsonObject = json.loads(text)
        except ValueError as error:
            raise ContractViolationError(f"{self._source}: frame is not JSON: {text!r}") from error
        self._validator.validate(ContractKind.WS_SERVER_MESSAGE, message, self._source)
        return Frame(arrived, message, arrived_wall)

    def is_alive(self) -> bool:
        """Whether the server still answers a ping."""
        return bool(self._open_connection().ping().wait(PONG_TIMEOUT_S))

    def _send_text(self, text: str) -> None:
        self._open_connection().send(text)

    def _open_connection(self) -> ClientConnection:
        if self._connection is None:
            raise RuntimeError("the WebSocket session is not open")
        return self._connection


class WebSocketHandshake:
    """Opens /ws only to learn how the handshake is answered."""

    @staticmethod
    def refusal_status(url: str, cookie: str | None = None) -> int | None:
        """The HTTP status that refused the upgrade, or None when the connection was accepted."""
        headers = {"Cookie": f"ta_session={cookie}"} if cookie else {}
        try:
            with connect(url, open_timeout=OPEN_TIMEOUT_S, additional_headers=headers):
                return None
        except InvalidStatus as refused:
            return int(refused.response.status_code)
