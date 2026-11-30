"""The gateway set: the producers on Kafka, the gateway's own log and metrics, the documented operations.

The checks of `sets/gateway/` call the gateway directly, publish to the topics it consumes with the accounts
of the producers named in contracts/streams.md (candles: market-data, events: strategy-execution, runs:
strategy-management) and compare what the gateway relays with what was published and with the stubs' answers.
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx
import yaml

from acceptance.bridge import HostBridge
from acceptance.collector import FrameCollector
from acceptance.contracts import ContractKind, ContractValidator
from acceptance.hostfacts import HostFacts
from acceptance.jsontypes import JsonObject
from acceptance.kafka import KafkaPublisher
from acceptance.polling import Poller
from acceptance.rest import ApiResponse
from acceptance.websocket import Frame, WebSocketSession

RUNS_TOPIC = "strategy.runs.v1"
RUN_MESSAGE_TYPE = "run.state_changed"
RUN_PRODUCER = "strategy-management"
SCHEMA_VERSION = 1
WALL_CLOCK_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"
SESSION_PATH = "/api/v1/session"
RUNS_PATH = "/api/v1/runs"
RUN_ID_TEMPLATE = "{run_id}"
AUTH_EXEMPT = frozenset({("POST", SESSION_PATH), ("DELETE", SESSION_PATH)})
CORRELATION_HEADER = "x-correlation-id"
PROBLEM_MEDIA_TYPE = "application/problem+json"
METRICS_TIMEOUT_S = 5.0
FRAME_WAIT_S = 0.5
LOG_BRIDGE_TIMEOUT_S = 120.0


class RunMessages:
    """The state changes of one run as strategy-management publishes them on strategy.runs.v1."""

    def __init__(self, strategy_id: str, instrument: str, timeframe: str) -> None:
        """A new run of strategy_id on instrument and timeframe, in state created (no message yet)."""
        self._run_id = str(uuid.uuid4())
        created = self._now()
        self._document: JsonObject = {
            "run_id": self._run_id,
            "strategy_id": strategy_id,
            "instrument": instrument,
            "timeframe": timeframe,
            "mode": "live",
            "state": "created",
            "state_version": 0,
            "created_at": created,
            "updated_at": created,
        }

    @property
    def run_id(self) -> str:
        """The id of the run."""
        return self._run_id

    def change(self, state: str, reason: str | None = None) -> JsonObject:
        """The message of the next state change (state_version + 1), contracts/streams.md rules 1 and 2."""
        now = self._now()
        document = dict(self._document)
        document["state"] = state
        document["state_version"] = int(document["state_version"]) + 1
        document["updated_at"] = now
        if state == "running":
            document["started_at"] = now
        if state in ("stopped", "completed", "failed"):
            document["stopped_at"] = now
        if reason is not None:
            document["state_reason"] = reason
        self._document = document
        return self.message_of(document)

    @staticmethod
    def message_of(document: JsonObject) -> JsonObject:
        """The stream message of a run document; message_id is UUIDv5 of run_id and state_version."""
        namespace = uuid.UUID(str(document["run_id"]))
        return {
            "message_id": str(uuid.uuid5(namespace, str(document["state_version"]))),
            "type": RUN_MESSAGE_TYPE,
            "schema_version": SCHEMA_VERSION,
            "produced_at": RunMessages._now(),
            "producer": RUN_PRODUCER,
            "payload": dict(document),
        }

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).strftime(WALL_CLOCK_FORMAT)[:-4] + "Z"


class RunPublisher:
    """Publishes run messages as strategy-management does: validated, key run_id, its account."""

    def __init__(self, publisher: KafkaPublisher, validator: ContractValidator) -> None:
        """Publish through publisher; every message is validated first."""
        self._publisher = publisher
        self._validator = validator

    def publish(self, message: JsonObject) -> None:
        """Publish one message of strategy.runs.v1."""
        self._validator.validate(ContractKind.RUN_MESSAGE, message, f"kafka-out:{RUNS_TOPIC}")
        payload: JsonObject = message["payload"]
        self._publisher.publish(RUNS_TOPIC, str(payload["run_id"]), json.dumps(message).encode("utf-8"))


@dataclass(frozen=True)
class AuditLine:
    """One audit line of the gateway log."""

    action: str
    username: str


class GatewayLog:
    """The JSON lines of the gateway's container log (a service set has no Loki)."""

    def __init__(self, text: str) -> None:
        """Parse the log text; lines that are not JSON objects are kept only as text."""
        self._text = text
        self._entries: list[JsonObject] = []
        for line in text.splitlines():
            start = line.find("{")
            if start < 0:
                continue
            try:
                entry = json.loads(line[start:])
            except ValueError:
                continue
            if isinstance(entry, dict):
                self._entries.append(entry)

    def audit(self, action: str, username: str) -> list[AuditLine]:
        """The audit lines (audit true, info level) of action for username."""
        return [
            AuditLine(str(entry["action"]), str(entry["username"]))
            for entry in self._entries
            if entry.get("audit") is True
            and entry.get("level") == "info"
            and entry.get("action") == action
            and entry.get("username") == username
        ]

    def mentions(self, text: str) -> bool:
        """Whether text appears anywhere in the log."""
        return text in self._text


class GatewayLogReader:
    """Fetches the gateway's container log through the host bridge."""

    def __init__(self, bridge: HostBridge, facts: HostFacts) -> None:
        """Use bridge to collect and facts to read."""
        self._bridge = bridge
        self._facts = facts
        self._reads = 0

    def read(self) -> GatewayLog:
        """The log of gateway so far."""
        self._reads += 1
        name = f"gateway-log-{self._reads}"
        self._bridge.perform("gateway-logs", LOG_BRIDGE_TIMEOUT_S, {"FACT": name})
        return GatewayLog(self._facts.text(f"{name}.log"))


class GatewayOperations:
    """The operations of gateway.openapi.yaml under /api, with a random run id in the path."""

    def __init__(self, contracts_dir: Path) -> None:
        """Read the gateway contract."""
        document = yaml.safe_load(
            (contracts_dir / "openapi" / "gateway.openapi.yaml").read_text(encoding="utf-8")
        )
        self._paths: JsonObject = document["paths"]

    def protected(self) -> list[tuple[str, str]]:
        """(method, path) of every /api operation except login and logout."""
        calls = []
        for path, operations in self._paths.items():
            if not str(path).startswith("/api"):
                continue
            for method in operations:
                if (str(method).upper(), path) not in AUTH_EXEMPT:
                    calls.append((str(method).upper(), str(path).replace(RUN_ID_TEMPLATE, str(uuid.uuid4()))))
        return calls


class GatewayMetrics:
    """Counters of the gateway's /metrics (Prometheus text format)."""

    def __init__(self, url: str) -> None:
        """Read from url."""
        self._url = url

    def counter(self, name: str) -> float:
        """The sum of every sample of a counter (0 when it has none yet)."""
        text = httpx.get(self._url, timeout=METRICS_TIMEOUT_S).text
        total = 0.0
        for line in text.splitlines():
            if line.startswith(f"{name} ") or line.startswith(f"{name}{{"):
                total += float(line.rsplit(" ", 1)[1])
        return total


class ProblemRelay:
    """Compares the gateway's answer with the answer of the internal service it forwarded the request to."""

    @staticmethod
    def assert_relayed(through_gateway: ApiResponse, direct: ApiResponse, what: str) -> None:
        """Status, media type and problem body unchanged; the correlation id is the gateway's."""
        assert through_gateway.status_code == direct.status_code, (
            f"{what}: gateway {through_gateway.status_code}, service {direct.status_code}"
        )
        assert through_gateway.content_type.startswith(PROBLEM_MEDIA_TYPE), (
            f"{what}: {through_gateway.content_type}"
        )
        relayed = {key: value for key, value in through_gateway.body.items() if key != "correlation_id"}
        original = {key: value for key, value in direct.body.items() if key != "correlation_id"}
        assert relayed == original, f"{what}: gateway {through_gateway.body}, service {direct.body}"
        assert through_gateway.body.get("correlation_id") == through_gateway.correlation_id, (
            f"{what}: correlation id of the body {through_gateway.body.get('correlation_id')} is not the "
            f"one of the answer {through_gateway.correlation_id}"
        )


class InvalidFrameProbe:
    """Sends invalid frames on /ws and checks the answers (NC-I1-04, NC-I2-08)."""

    FRAMES = ("this is not json", '{"hello": "world"}', '{"action": "explode", "subscription": {}}')

    def __init__(self, socket: WebSocketSession, timeout_s: float) -> None:
        """Use an open socket; each answer must arrive within timeout_s."""
        self._socket = socket
        self._timeout_s = timeout_s

    def answers(self) -> list[tuple[str, str]]:
        """(sent text, type of the answer frame) for every invalid frame, in order."""
        result = []
        for text in self.FRAMES:
            self._socket.send_unvalidated(text)
            result.append((text, self.next_frame(f"an answer to {text!r}").type))
        return result

    def next_frame(self, description: str) -> Frame:
        """The next server frame; AssertionError when none arrives in time."""
        deadline = time.monotonic() + self._timeout_s
        while time.monotonic() < deadline:
            frame = self._socket.receive(FRAME_WAIT_S)
            if frame is not None:
                return frame
        raise AssertionError(f"no frame within {self._timeout_s} s: {description}")


class Payloads:
    """Helpers on the payloads of relayed frames."""

    @staticmethod
    def of(frames: Sequence[Frame], frame_type: str) -> list[JsonObject]:
        """The payloads of the frames of one type, in arrival order."""
        return [frame.message["payload"] for frame in frames if frame.type == frame_type]


class Subscribers:
    """Waits on FrameCollector connections of the gateway (acceptance/collector.py)."""

    def __init__(self, timeout_s: float, interval_s: float = FRAME_WAIT_S) -> None:
        """Wait at most timeout_s for each condition."""
        self._timeout_s = timeout_s
        self._poller = Poller(interval_s)

    def subscribed(self, collector: FrameCollector, count: int, name: str) -> None:
        """Until the connection has count `subscribed` answers."""
        self._poller.until_true(
            lambda: len(collector.frames("subscribed")) >= count,
            self._timeout_s,
            f"{count} subscribed answers on {name}",
        )

    def payloads(self, collector: FrameCollector, frame_type: str, count: int, name: str) -> list[JsonObject]:
        """Until the connection has at least count frames of frame_type; their payloads in arrival order."""
        return self._poller.until(
            lambda: found if len(found := Payloads.of(collector.frames(), frame_type)) >= count else None,
            self._timeout_s,
            f"{count} {frame_type} frames on {name}",
        )

    def collected(
        self, probe: Callable[[], list[JsonObject]], count: int, description: str
    ) -> list[JsonObject]:
        """Until probe returns at least count items; the first count of them."""
        found = self._poller.until(
            lambda: items if len(items := probe()) >= count else None, self._timeout_s, description
        )
        return found[:count]
