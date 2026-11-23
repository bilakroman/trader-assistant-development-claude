"""Observation of one complete replay from its first message: Kafka messages and REST snapshots taken while it runs."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime

from acceptance.bridge import HostBridge
from acceptance.candlereader import FAR_FUTURE, CandleReader, SourceReader
from acceptance.contracts import ContractKind, ContractValidator
from acceptance.jsontypes import JsonObject
from acceptance.kafka import ParsedMessage, TopicTap, ValidatedView
from acceptance.oracle import parse_utc
from acceptance.polling import Poller

CANDLES_TOPIC = "market.candles.v1"
RESTART_OPERATION = "market-data-restart"
BRIDGE_TIMEOUT_S = 180.0
TIMEFRAMES = ("M1", "M5", "M15", "H1")
SNAPSHOT_PROGRESS = (0.15, 0.55)
FIRST_CANDLE_TIMEOUT_S = 120.0
FINISH_TIMEOUT_S = 300.0
SETTLE_S = 3.0
POLL_S = 0.2


@dataclass(frozen=True)
class Snapshot:
    """REST answers taken at one moment of the replay, bracketed by two reads of the cursor."""

    cursor_before: datetime
    cursor_after: datetime
    with_to: dict[str, list[JsonObject]]
    without_to: dict[str, list[JsonObject]]


@dataclass
class ReplayRecording:
    """Everything one watched replay produced."""

    first_source: JsonObject = field(default_factory=dict)
    messages: list[ParsedMessage] = field(default_factory=list)
    arrival_times: list[float] = field(default_factory=list)
    snapshots: list[Snapshot] = field(default_factory=list)
    final_source: JsonObject = field(default_factory=dict)
    messages_after_settle: int = 0


class ReplayWatcher:
    """Restarts market-data through the host bridge and records the replay that follows."""

    def __init__(
        self,
        bridge: HostBridge,
        validator: ContractValidator,
        bootstrap: str,
        sources: SourceReader,
        candles: CandleReader,
        total_rows: int,
    ) -> None:
        """Collaborators; total_rows is the number of M1 rows of the fixture."""
        self._bridge = bridge
        self._validator = validator
        self._bootstrap = bootstrap
        self._sources = sources
        self._candles = candles
        self._total_rows = total_rows

    def watch(self) -> ReplayRecording:
        """Tap the topic, restart market-data, sample while the replay runs, wait for `finished`."""
        recording = ReplayRecording()
        tap = TopicTap(self._bootstrap, CANDLES_TOPIC, from_beginning=False)
        tap.start()
        try:
            self._bridge.request(RESTART_OPERATION, BRIDGE_TIMEOUT_S)
            recording.first_source = self._wait_first_candle()
            self._sample_until_finished(recording)
            time.sleep(SETTLE_S)
            recording.final_source = self._sources.read()
            before = len(tap.records())
            time.sleep(SETTLE_S)
            recording.messages_after_settle = len(tap.records()) - before
            view = ValidatedView(tap, ContractKind.CANDLE_MESSAGE, self._validator)
            recording.messages = view.refresh()
            recording.arrival_times = [record.received_at for record in tap.records()]
        finally:
            tap.stop()
        return recording

    def _wait_first_candle(self) -> JsonObject:
        def probe() -> JsonObject | None:
            try:
                source = self._sources.read()
            except AssertionError:
                return None
            return source if source.get("cursor_time") else None

        return Poller(POLL_S).until(probe, FIRST_CANDLE_TIMEOUT_S, "the first replayed candle")

    def _sample_until_finished(self, recording: ReplayRecording) -> None:
        targets = list(SNAPSHOT_PROGRESS)
        deadline = time.monotonic() + FINISH_TIMEOUT_S
        while time.monotonic() < deadline:
            source = self._sources.read()
            if source["state"] == "finished":
                return
            progress = self._progress(parse_utc(str(source["cursor_time"])), source)
            if targets and progress >= targets[0]:
                targets.pop(0)
                recording.snapshots.append(self._snapshot(parse_utc(str(source["cursor_time"]))))
            time.sleep(POLL_S)
        raise AssertionError("the replay did not finish")

    def _progress(self, cursor: datetime, source: JsonObject) -> float:
        first = parse_utc(str(source["data_first_time"]))
        last = parse_utc(str(source["data_last_time"]))
        return (cursor - first) / (last - first)

    def _snapshot(self, cursor_before: datetime) -> Snapshot:
        with_to = {tf: self._candles.history(tf, FAR_FUTURE) for tf in TIMEFRAMES}
        without_to = {tf: self._candles.latest(tf) for tf in TIMEFRAMES}
        after = self._sources.cursor()
        assert after is not None, "the cursor vanished"
        return Snapshot(cursor_before, after, with_to, without_to)
