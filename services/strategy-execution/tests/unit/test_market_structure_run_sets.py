"""The live run of the market structure module on the approved sets 7 and 8 (AC-I7-10, AC-I7-11)."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from domain.candle import Candle
from domain.history_request import HistoryRequest
from domain.market_structure.marker_drafts import MarkerDrafts
from domain.market_structure.market_structure import MarketStructure, StructureUpdate
from domain.market_structure.minute_tape import MinuteTape
from domain.market_structure.run_settings import DeadlineFraction
from domain.market_structure.structure_run import StructureRun
from domain.market_structure.threshold import FixedThreshold
from domain.market_structure.timeframe_markup import TimeframeMarkup
from domain.market_structure.timeframe_versions import TimeframeVersions
from domain.market_structure.version_builder import VersionBuilder
from domain.timeframe import Timeframe

SETS_DIR = Path(__file__).parent.parent / "market_structure_sets"
MINUTE_FORMAT = "%Y-%m-%dT%H:%M"
INSTRUMENT = "EURUSD"
DAY = "2026-01-12"
MARKED = (Timeframe.H1, Timeframe.M5, Timeframe.M3)
DEADLINE_FRACTION = DeadlineFraction(2, 3)
HISTORY_SEQUENCE = 1


def _minute(text: str) -> datetime:
    return datetime.strptime(text, MINUTE_FORMAT).replace(tzinfo=UTC)


def _text(value: datetime) -> str:
    return value.strftime(MINUTE_FORMAT)


def _clock(text: str) -> datetime:
    return datetime.strptime(f"{DAY}T{text}", f"%Y-%m-%dT%H:%M:%S.%f").replace(tzinfo=UTC)


def _fraction_text(at: datetime) -> str:
    return at.strftime("%H:%M:%S.") + str(at.microsecond // 100000)


@dataclass(frozen=True)
class Row:
    """One row of `candles.csv`: a live version or one candle of a history answer."""

    step: int
    kind: str
    at: datetime
    candle: Candle
    request: str


def _load_rows(set_id: str) -> list[Row]:
    rows: list[Row] = []
    with (SETS_DIR / set_id / "candles.csv").open(newline="") as handle:
        for raw in csv.DictReader(handle):
            live = raw["kind"] == "live"
            at = _clock(raw["at"])
            candle = Candle(
                INSTRUMENT,
                raw["timeframe"],
                _minute(raw["open_time"]),
                Decimal(raw["open"]),
                Decimal(raw["high"]),
                Decimal(raw["low"]),
                Decimal(raw["close"]),
                raw["is_closed"] == "true",
                int(raw["sequence"]) if raw["sequence"] else HISTORY_SEQUENCE,
                produced_at=at if live else None,
            )
            rows.append(Row(int(raw["step"]), raw["kind"], at, candle, raw["request"]))
    return rows


def _load_json(set_id: str, name: str) -> dict[str, Any]:
    with (SETS_DIR / set_id / name).open() as handle:
        loaded: dict[str, Any] = json.load(handle)
    return loaded


class RecordingStructure(MarketStructure):
    """The real structure that also remembers what was taken into it, in order."""

    def __init__(self, markups: dict[str, TimeframeMarkup]) -> None:
        super().__init__(markups["H1"], markups["M5"], markups["M3"])
        self.taken: list[tuple[Candle, datetime]] = []
        self.updates: list[StructureUpdate] = []

    def on_version(self, candle: Candle, minute: datetime) -> StructureUpdate:
        update = super().on_version(candle, minute)
        self.taken.append((candle, minute))
        self.updates.append(update)
        return update


class SetRun:
    """The run of a set: fixed thresholds of the set, the stream row by row, the history answers by request."""

    def __init__(self, set_id: str, late_versions: bool) -> None:
        thresholds = _load_json(set_id, "set.json")["thresholds"]
        markups = {
            name: TimeframeMarkup(Timeframe(name), FixedThreshold(Decimal(thresholds[name]["value"])))
            for name in ("H1", "M5", "M3")
        }
        self.structure = RecordingStructure(markups)
        tape = MinuteTape()
        builder = VersionBuilder()
        self.versions = tuple(TimeframeVersions(tf, tape, builder, late_versions) for tf in MARKED)
        self.run = StructureRun(self.structure, self.versions, tape, DEADLINE_FRACTION, MarkerDrafts())
        self.history: dict[str, list[Candle]] = {}
        self.last_taken: dict[str, str | None] = {"M3": None, "M5": None, "H1": None}
        self.pending: HistoryRequest | None = None
        self.seen: set[tuple[str, str, Decimal]] = set()

    def collect_history(self, rows: list[Row]) -> None:
        for row in rows:
            if row.kind == "history":
                self.history.setdefault(row.request, []).append(row.candle)

    def step(self, row: Row) -> dict[str, Any]:
        """Process one row; return what the step did, in the vocabulary of `expected.json`."""
        taken_before = len(self.structure.taken)
        requests: list[dict[str, Any]] = []
        if row.kind == "live":
            self.run.on_version(row.candle)
            requests = self._answer(row)
        else:
            self._history_row(row)
        feeds = self.structure.taken[taken_before:]
        changes = [
            {"timeframe": update.timeframe.value, **dict(change.describe())}
            for update in self.structure.updates[taken_before:]
            for change in update.changes
        ]
        records = [self._feed(candle, minute) for candle, minute in feeds]
        for candle, minute in feeds:
            self.last_taken[candle.timeframe] = _text(minute)
        return {
            "feeds": records,
            "changes": changes,
            "requests": requests,
            "synchronized_moment": _text(self._sync()),
            "taken": dict(self.last_taken),
        }

    def _sync(self) -> datetime:
        moment = self.run.synchronized_moment()
        assert moment is not None
        return moment

    def _answer(self, row: Row) -> list[dict[str, Any]]:
        records = []
        for request in self.run.requests():
            records.append(self._record(request, row))
            self.pending = request
        return records

    def _record(self, request: HistoryRequest, row: Row) -> dict[str, Any]:
        return {
            "timeframe": request.timeframe.value,
            "start": _text(request.start),
            "end": _text(request.end),
            "reason": request.purpose.value,
            "time": _fraction_text(row.at),
            "instrument": INSTRUMENT,
            "result": "complete",
            "warm_up": request.purpose.is_warm_up(),
        }

    def _history_row(self, row: Row) -> None:
        # one history row carries the whole answer of its request: the first row of the range answers it
        label = row.request
        candles = self.history[label]
        if row.candle is not candles[0]:
            return
        assert self.pending is not None
        self.run.on_history(self.pending, candles)

    def _origin(self, candle: Candle, minute: datetime) -> str:
        # a version rebuilt from M1 carries no production time; a real one always does; the close identifies
        # the M1 version (the open and the closed version of one minute close differently)
        key = (candle.timeframe, _text(minute), candle.close)
        if candle.produced_at is None:
            self.seen.add(key)
            return "restored"
        return "real after restored" if key in self.seen else "real"

    def _feed(self, candle: Candle, minute: datetime) -> dict[str, Any]:
        return {
            "origin": self._origin(candle, minute),
            "timeframe": candle.timeframe,
            "open_time": _text(candle.open_time),
            "minute": _text(minute),
            "open": str(candle.open),
            "high": str(candle.high),
            "low": str(candle.low),
            "close": str(candle.close),
            "closed": candle.is_closed,
        }


def _by_timeframe(records: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        grouped.setdefault(record["timeframe"], []).append(record)
    return grouped


def _run_set(set_id: str, expected_file: str) -> tuple[SetRun, dict[str, Any]]:
    expected = _load_json(set_id, expected_file)
    rows = _load_rows(set_id)
    run = SetRun(set_id, expected["late_versions"])
    run.collect_history(rows)
    assert len(rows) == len(expected["steps"])
    for row, expected_step in zip(rows, expected["steps"], strict=True):
        assert expected_step["step"] == row.step
        actual = run.step(row)
        message = f"step {row.step}"
        # the order between timeframes is not a rule (the markups are independent): compare per timeframe
        assert _by_timeframe(actual["feeds"]) == _by_timeframe(expected_step["feeds"]), message
        assert _by_timeframe(actual["changes"]) == _by_timeframe(expected_step["changes"]), message
        assert actual["requests"] == expected_step["requests"], message
        assert actual["synchronized_moment"] == expected_step["synchronized_moment"], message
        assert actual["taken"] == expected_step["taken"], message
    return run, expected


def _assert_completeness(run: SetRun, expected: dict[str, Any]) -> None:
    for minute_text, per_timeframe in expected["completeness"].items():
        for timeframe, origin in per_timeframe.items():
            actual = run.run.completeness(Timeframe(timeframe), _minute(minute_text))
            assert actual is not None
            assert actual.value == origin, f"{minute_text} {timeframe}"


class TestRecoverySet:
    """Set 7: a missing version, a lost M1 range, the rows of the table of MS-35, the switch."""

    def test_switch_on_every_step_and_completeness(self) -> None:
        run, expected = _run_set("07-recovery", "expected.json")

        _assert_completeness(run, expected)

    def test_switch_off_skips_the_late_versions(self) -> None:
        run, expected = _run_set("07-recovery", "expected-switch-off.json")

        assert expected["late_versions"] is False
        _assert_completeness(run, expected)


class TestSynchronizationSet:
    """Set 8: one moment across H1, M5 and M3; a gap that waits for the history."""

    def test_every_step_and_completeness(self) -> None:
        run, expected = _run_set("08-synchronization", "expected.json")

        _assert_completeness(run, expected)


