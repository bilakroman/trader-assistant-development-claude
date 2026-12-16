"""The warm-up and thresholds of the market structure module on the approved set 9 (AC-I7-09, NC-I7-03)."""

from __future__ import annotations

import csv
import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from domain.candle import Candle
from domain.history_request import HistoryRequest
from domain.market_structure.marker_drafts import MarkerDrafts
from domain.market_structure.market_structure import MarketStructure, StructureUpdate
from domain.market_structure.minute_tape import MinuteTape
from domain.market_structure.run_settings import DeadlineFraction
from domain.market_structure.structure_run import StructureRun
from domain.market_structure.structure_warm_up import StructureWarmUp
from domain.market_structure.threshold import AtrSettings, AtrThreshold
from domain.market_structure.timeframe_markup import TimeframeMarkup
from domain.market_structure.timeframe_versions import TimeframeVersions
from domain.market_structure.version_builder import VersionBuilder
from domain.timeframe import Timeframe
from tests.unit.test_market_structure_sets import _assert_final, _final_of

SET_DIR = Path(__file__).parent.parent / "market_structure_sets" / "09-warm-up-threshold"
SCENARIOS = ["main", "few-pairs", "short-history"]
MINUTE_FORMAT = "%Y-%m-%dT%H:%M"
LIVE_DAY = "2026-02-03"
INSTRUMENT = "EURUSD"
MARKED = (Timeframe.H1, Timeframe.M5, Timeframe.M3)
LIVE_SEQUENCE_FALLBACK = 1


def _minute(text: str) -> datetime:
    return datetime.strptime(text, MINUTE_FORMAT).replace(tzinfo=UTC)


def _text(value: datetime) -> str:
    return value.strftime(MINUTE_FORMAT)


def _load_json(scenario: str, name: str) -> dict[str, Any]:
    with (SET_DIR / scenario / name).open() as handle:
        loaded: dict[str, Any] = json.load(handle)
    return loaded


def _atr_settings(scenario: str) -> AtrSettings:
    """The ATR settings the expected values of the set were computed with."""
    named = _load_json(scenario, "set.json")
    return AtrSettings(named["atr_period"], Decimal(named["atr_multiplier"]))


def _marker_id(event: dict[str, str]) -> str:
    return event["marker_id"]


def _decimals(texts: dict[str, str | None]) -> dict[str, Decimal | None]:
    return {key: None if text is None else Decimal(text) for key, text in texts.items()}


def _history(scenario: str) -> dict[str, list[Candle]]:
    candles: dict[str, list[Candle]] = {}
    with (SET_DIR / scenario / "history.csv").open(newline="") as handle:
        for raw in csv.DictReader(handle):
            candles.setdefault(raw["timeframe"], []).append(
                Candle(
                    INSTRUMENT,
                    raw["timeframe"],
                    _minute(raw["open_time"]),
                    Decimal(raw["open"]),
                    Decimal(raw["high"]),
                    Decimal(raw["low"]),
                    Decimal(raw["close"]),
                    True,
                    LIVE_SEQUENCE_FALLBACK,
                )
            )
    return candles


def _live(scenario: str) -> list[tuple[int, Candle]]:
    rows: list[tuple[int, Candle]] = []
    path = SET_DIR / scenario / "live.csv"
    if not path.exists():
        return rows
    with path.open(newline="") as handle:
        for raw in csv.DictReader(handle):
            produced = datetime.strptime(f"{LIVE_DAY}T{raw['at']}", "%Y-%m-%dT%H:%M:%S.%f").replace(
                tzinfo=UTC
            )
            rows.append(
                (
                    int(raw["step"]),
                    Candle(
                        INSTRUMENT,
                        raw["timeframe"],
                        _minute(raw["open_time"]),
                        Decimal(raw["open"]),
                        Decimal(raw["high"]),
                        Decimal(raw["low"]),
                        Decimal(raw["close"]),
                        raw["is_closed"] == "true",
                        int(raw["sequence"]),
                        produced_at=produced,
                    ),
                )
            )
    return rows


class RecordingStructure(MarketStructure):
    """The real structure that remembers the updates it made."""

    def __init__(self, markups: dict[Timeframe, TimeframeMarkup]) -> None:
        super().__init__(markups[Timeframe.H1], markups[Timeframe.M5], markups[Timeframe.M3])
        self.updates: list[StructureUpdate] = []

    def on_version(self, candle: Candle, minute: datetime) -> StructureUpdate:
        update = super().on_version(candle, minute)
        self.updates.append(update)
        return update


class WarmedRun:
    """The module built as the strategy builds it, with the thresholds kept to be looked at."""

    def __init__(self, scenario: str) -> None:
        settings = _atr_settings(scenario)
        self.thresholds = {timeframe: AtrThreshold(settings) for timeframe in MARKED}
        self.markups = {
            timeframe: TimeframeMarkup(timeframe, self.thresholds[timeframe]) for timeframe in MARKED
        }
        self.structure = RecordingStructure(self.markups)
        tape = MinuteTape()
        builder = VersionBuilder()
        versions = tuple(TimeframeVersions(timeframe, tape, builder, True) for timeframe in MARKED)
        drafts = MarkerDrafts()
        self.warm_up = StructureWarmUp(self.structure, versions, tape, builder, drafts)
        self.run = StructureRun(self.structure, versions, tape, DeadlineFraction(), drafts)
        self.history = _history(scenario)
        self.requests: list[dict[str, Any]] = []
        self.snapshot: list[dict[str, str]] = []
        self.clock: datetime | None = None

    def warm(self, start: datetime) -> None:
        pending = self.warm_up.first_requests(start)
        while pending:
            request = pending.pop(0)
            answer = [
                candle
                for candle in self.history.get(request.timeframe.value, [])
                if request.start <= candle.open_time < request.end
            ]
            self.requests.append(self._record(request, len(answer)))
            pending.extend(self.warm_up.on_history(request, answer))
        for draft in self.warm_up.finish():
            details = draft.details
            assert details is not None
            self.snapshot.append(
                {
                    "marker_id": str(details.marker_id),
                    "action": str(details.marker_action.value if details.marker_action else None),
                    "timeframe": details.timeframe,
                    "minute": _text(draft.event_time),
                    "text": draft.content.text,
                }
            )

    @staticmethod
    def _record(request: HistoryRequest, count: int) -> dict[str, Any]:
        return {
            "timeframe": request.timeframe.value,
            "start": _text(request.start),
            "end": _text(request.end),
            "reason": request.purpose.value,
            "result": "complete",
            "candles": count,
        }

    def threshold_values(self) -> dict[str, Decimal | None]:
        return {timeframe.value: self.thresholds[timeframe].value() for timeframe in MARKED}

    def live(self, step: int, candle: Candle) -> dict[str, Any]:
        taken = len(self.structure.updates)
        if candle.timeframe == "M1":
            self.clock = candle.open_time
        self.run.on_version(candle)
        assert self.clock is not None
        changes = [
            dict(change.describe()) for update in self.structure.updates[taken:] for change in update.changes
        ]
        record: dict[str, Any] = {
            "step": step,
            "timeframe": candle.timeframe,
            "minute": _text(self.clock),
            "threshold": None,
            "ready": None,
            "changes": changes,
        }
        if candle.timeframe != "M1":
            value = self.thresholds[Timeframe(candle.timeframe)].value()
            record["threshold"] = value
            record["ready"] = value is not None
        return record

    def states(self) -> dict[str, dict[str, Any]]:
        return {timeframe.value: _final_of(self.markups[timeframe]) for timeframe in MARKED}


@pytest.mark.parametrize("scenario", SCENARIOS)
class TestWarmUpSet:
    """Set 9: the requests, the state after the warm-up, the thresholds in the live phase."""

    def test_history_requests_are_those_of_the_rules(self, scenario: str) -> None:
        expected = _load_json(scenario, "expected.json")
        warmed = WarmedRun(scenario)

        warmed.warm(_minute(expected["analysis_start"]))

        assert warmed.requests == expected["history_requests"]

    def test_state_thresholds_and_events_after_the_warm_up(self, scenario: str) -> None:
        expected = _load_json(scenario, "expected.json")
        warmed = WarmedRun(scenario)

        warmed.warm(_minute(expected["analysis_start"]))

        assert warmed.threshold_values() == _decimals(expected["thresholds_after_warm_up"])
        for timeframe, state in warmed.states().items():
            _assert_final(state, expected["state_after_warm_up"][timeframe])
        # MS-26 names the set of events, not their order
        assert sorted(warmed.snapshot, key=_marker_id) == sorted(
            expected["snapshot_create_events"], key=_marker_id
        )

    def test_live_steps_thresholds_and_final_state(self, scenario: str) -> None:
        expected = _load_json(scenario, "expected.json")
        warmed = WarmedRun(scenario)
        warmed.warm(_minute(expected["analysis_start"]))
        rows = _live(scenario)

        assert len(rows) == len(expected["live_steps"])
        for (step, candle), expected_step in zip(rows, expected["live_steps"], strict=True):
            actual = warmed.live(step, candle)
            threshold = expected_step["threshold"]
            expected_step = {**expected_step, "threshold": None if threshold is None else Decimal(threshold)}
            assert actual == expected_step, f"step {step}"

        if not rows:
            return
        assert warmed.threshold_values() == _decimals(expected["thresholds_after_live"])
        for timeframe, state in warmed.states().items():
            _assert_final(state, expected["state_after_live"][timeframe])
