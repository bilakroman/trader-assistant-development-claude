"""WebSocket client of /ws that validates every frame in both directions."""

from __future__ import annotations

import json
import time
from contextlib import ExitStack
from dataclasses import dataclass
from types import TracebackType

from websockets.sync.client import ClientConnection, connect

from acceptance.contracts import ContractKind, ContractValidator, ContractViolationError
from acceptance.jsontypes import JsonObject

OPEN_TIMEOUT_S = 10.0
PONG_TIMEOUT_S = 5.0


@dataclass(frozen=True)
class Frame:
    """A validated server frame and the moment it arrived."""

    received_at: float
    message: JsonObject

    @property
    def type(self) -> str:
        """The frame type, for example candle or error."""
        return str(self.message["type"])


class WebSocketSession:
    """One connection to /ws."""

    def __init__(self, url: str, validator: ContractValidator, source: str = "ws:client") -> None:
        """Connect to url when entered; source labels the validation ledger entries."""
        self._url = url
        self._validator = validator
        self._source = source
        self._connection: ClientConnection | None = None
        self._exit_stack = ExitStack()

    def __enter__(self) -> WebSocketSession:
        """Open the connection."""
        self._connection = self._exit_stack.enter_context(connect(self._url, open_timeout=OPEN_TIMEOUT_S))
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the connection."""
        self._exit_stack.close()

    def subscribe(self, channel: str, instrument: str, timeframe: str) -> None:
        """Send a valid subscribe frame."""
        message = {
            "action": "subscribe",
            "subscription": {"channel": channel, "instrument": instrument, "timeframe": timeframe},
        }
        self._validator.validate(ContractKind.WS_CLIENT_MESSAGE, message, self._source)
        self._send_text(json.dumps(message))

    def send_unvalidated(self, text: str) -> None:
        """Send a frame that is invalid on purpose."""
        self._send_text(text)

    def receive(self, timeout_s: float) -> Frame | None:
        """Next server frame, validated; None when nothing arrives within timeout_s."""
        try:
            text = self._open_connection().recv(timeout=timeout_s)
        except TimeoutError:
            return None
        arrived = time.monotonic()
        try:
            message: JsonObject = json.loads(text)
        except ValueError as error:
            raise ContractViolationError(f"{self._source}: frame is not JSON: {text!r}") from error
        self._validator.validate(ContractKind.WS_SERVER_MESSAGE, message, self._source)
        return Frame(arrived, message)

    def is_alive(self) -> bool:
        """Whether the server still answers a ping."""
        return bool(self._open_connection().ping().wait(PONG_TIMEOUT_S))

    def _send_text(self, text: str) -> None:
        self._open_connection().send(text)

    def _open_connection(self) -> ClientConnection:
        if self._connection is None:
            raise RuntimeError("the WebSocket session is not open")
        return self._connection
