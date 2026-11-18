"""A background reader of /ws that keeps every validated frame with its arrival time."""

from __future__ import annotations

import threading
from types import TracebackType

from acceptance.contracts import ContractValidator
from acceptance.websocket import Frame, WebSocketSession

READ_SLICE_S = 0.25
JOIN_TIMEOUT_S = 5.0


class FrameCollector:
    """Subscribes to channels and collects the frames until closed."""

    def __init__(
        self,
        url: str,
        validator: ContractValidator,
        cookie: str,
        subscriptions: list[tuple[str, str | None, str | None]],
        source: str = "ws:collector",
    ) -> None:
        """Subscribe to (channel, instrument, timeframe) triples once entered."""
        self._session = WebSocketSession(url, validator, source, cookie=cookie)
        self._subscriptions = subscriptions
        self._frames: list[Frame] = []
        self._errors: list[BaseException] = []
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._read, name="collector", daemon=True)

    def __enter__(self) -> FrameCollector:
        """Connect, subscribe and start reading."""
        self._session.__enter__()
        for channel, instrument, timeframe in self._subscriptions:
            self._session.subscribe(channel, instrument, timeframe)
        self._thread.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Stop reading and close."""
        self._stop.set()
        self._thread.join(JOIN_TIMEOUT_S)
        self._session.__exit__(exc_type, exc, traceback)

    def frames(self, frame_type: str | None = None) -> list[Frame]:
        """Frames received so far, optionally of one type; a reader failure is raised here."""
        with self._lock:
            if self._errors:
                raise self._errors[0]
            return [f for f in self._frames if frame_type is None or f.type == frame_type]

    def _read(self) -> None:
        while not self._stop.is_set():
            try:
                frame = self._session.receive(READ_SLICE_S)
            except BaseException as failure:  # noqa: BLE001 - handed to the checking thread
                with self._lock:
                    self._errors.append(failure)
                return
            if frame is not None:
                with self._lock:
                    self._frames.append(frame)
