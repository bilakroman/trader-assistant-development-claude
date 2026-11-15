"""Stages: observations that must be taken before the host changes the stack or collects logs.

A stage only records raw observations; the check that follows judges them.
Usage inside the test container: python -m acceptance.stages <stage>
"""

from __future__ import annotations

import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from acceptance.config import DeployDefaults, Settings
from acceptance.contracts import ContractKind, ContractValidator, ContractViolationError, ValidationLedger
from acceptance.history import HistoryQuery
from acceptance.jsontypes import JsonObject
from acceptance.kafka import KafkaPublisher, PublishedMessage, TopicTap, ValidatedView
from acceptance.observations import ObservationStore
from acceptance.rest import CandleApi
from acceptance.websocket import WebSocketSession

CANDLES_TOPIC = "market.candles.v1"
EVENTS_TOPIC = "strategy.events.v1"
SNAPSHOT_SIZE = 300
SNAPSHOT_FILE = "candles-seed42-first300.json"
NC02_FILE = "nc02-probe.json"
NC03_FILE = "nc03-publish.json"
SUBSCRIBE_TIMEOUT_S = 10.0
FRAME_WAIT_S = 0.5
OBSERVE_CANDLES_AFTER_PUBLISH = 2
EVENT_WAIT_IN_INTERVALS = 12
INVALID_JSON_BYTES = b"this is not json {"
INVALID_SCHEMA_EXAMPLE = "invalid.candle-message.numeric-price.json"
NC02_PROBES = 3
NC02_PAUSE_S = 1.0


class Stages:
    """The stages of the acceptance run."""

    def __init__(self, settings: Settings) -> None:
        """Wire the collaborators of the stages."""
        self._settings = settings
        self._validator = ContractValidator(
            settings.contracts_dir, ValidationLedger(settings.data_dir / "validation.jsonl")
        )
        self._history = HistoryQuery(DeployDefaults(settings.deploy_defaults_file))
        self._store = ObservationStore(settings.data_dir)

    def snapshot_history(self) -> None:
        """AC-I1-06, before the restart: the first 300 candles of the history."""
        self._validator.enter_scope("AC-I1-06")
        api = CandleApi(self._settings.web_url, self._validator, "rest:snapshot")
        response = api.candles(self._history.first_candles(SNAPSHOT_SIZE))
        self._store.write(SNAPSHOT_FILE, {"status": response.status_code, "items": response.items})

    def probe_stopped_market_data(self) -> None:
        """NC-I1-02, while market-data is stopped: request candles through the gateway and through web."""
        self._validator.enter_scope("NC-I1-02")
        observations: list[JsonObject] = []
        for via, base_url in (("gateway", self._settings.gateway_url), ("web", self._settings.web_url)):
            api = CandleApi(base_url, self._validator, f"rest:{via}")
            for _ in range(NC02_PROBES):
                observations.append(self._probe_once(via, api))
                time.sleep(NC02_PAUSE_S)
        self._store.write(NC02_FILE, observations)

    def publish_malformed_candles(self) -> None:
        """NC-I1-03: publish two malformed messages and record what the consumers deliver afterwards."""
        self._validator.enter_scope("NC-I1-03")
        key = f"{self._history.instrument}:{self._history.timeframe}"
        events_tap = TopicTap(self._settings.kafka_bootstrap, EVENTS_TOPIC, from_beginning=False)
        events_tap.start()
        events = ValidatedView(events_tap, ContractKind.STRATEGY_EVENT_MESSAGE, self._validator)
        try:
            with WebSocketSession(self._settings.websocket_url, self._validator, "ws:nc03") as socket:
                socket.subscribe("candles", self._history.instrument, self._history.timeframe)
                self._await_subscribed(socket)
                events_before = len(events.refresh())
                published = [
                    (
                        "invalid-json",
                        KafkaPublisher(self._settings.kafka_bootstrap).publish(
                            CANDLES_TOPIC, key, INVALID_JSON_BYTES
                        ),
                    ),
                    ("schema-invalid", self._publish_schema_invalid_example(key)),
                ]
                published_at = datetime.now(UTC).isoformat()
                candle_sequences, event_ids = self._observe_after_publish(socket, events, events_before)
        finally:
            events_tap.stop()
        self._store.write(
            NC03_FILE,
            {
                "topic": CANDLES_TOPIC,
                "published_at": published_at,
                "published": [{"kind": kind, "offset": message.offset} for kind, message in published],
                "candle_sequences_after": candle_sequences,
                "event_ids_after": event_ids,
            },
        )

    def _probe_once(self, via: str, api: CandleApi) -> JsonObject:
        try:
            response = api.candles(self._history.latest_candles())
        except ContractViolationError as violation:
            return {"via": via, "violation": str(violation)}
        return {
            "via": via,
            "status": response.status_code,
            "content_type": response.content_type,
            "body": response.body,
            "correlation_id": response.correlation_id,
        }

    def _publish_schema_invalid_example(self, key: str) -> PublishedMessage:
        example = Path(self._settings.contracts_dir) / "examples" / INVALID_SCHEMA_EXAMPLE
        return KafkaPublisher(self._settings.kafka_bootstrap).publish(
            CANDLES_TOPIC, key, example.read_bytes()
        )

    @staticmethod
    def _await_subscribed(socket: WebSocketSession) -> None:
        deadline = time.monotonic() + SUBSCRIBE_TIMEOUT_S
        while time.monotonic() < deadline:
            frame = socket.receive(FRAME_WAIT_S)
            if frame is not None and frame.type == "subscribed":
                return
        raise AssertionError("no 'subscribed' frame within the timeout")

    def _observe_after_publish(
        self, socket: WebSocketSession, events: ValidatedView, events_before: int
    ) -> tuple[list[int], list[str]]:
        candle_sequences: list[int] = []
        event_ids: list[str] = []
        deadline = time.monotonic() + EVENT_WAIT_IN_INTERVALS * self._settings.candle_interval_s
        while time.monotonic() < deadline:
            frame = socket.receive(FRAME_WAIT_S)
            if frame is not None and frame.type == "candle":
                candle_sequences.append(int(frame.message["payload"]["sequence"]))
            event_ids = [str(m.payload["event_id"]) for m in events.refresh()[events_before:]]
            if len(candle_sequences) >= OBSERVE_CANDLES_AFTER_PUBLISH and event_ids:
                break
        return candle_sequences, event_ids


class StageCli:
    """Dispatches `python -m acceptance.stages <stage>`."""

    def __init__(self, stages: Stages) -> None:
        """Dispatch to stages."""
        self._commands = {
            "snapshot-history": stages.snapshot_history,
            "probe-stopped-market-data": stages.probe_stopped_market_data,
            "publish-malformed-candles": stages.publish_malformed_candles,
        }

    def run(self, arguments: list[str]) -> int:
        """Run the named stage; unknown names are an error of the orchestrator."""
        if len(arguments) != 1 or arguments[0] not in self._commands:
            sys.stderr.write(f"usage: stages {{{'|'.join(self._commands)}}}\n")
            return 2
        self._commands[arguments[0]]()
        return 0


if __name__ == "__main__":
    sys.exit(StageCli(Stages(Settings.from_environment())).run(sys.argv[1:]))
