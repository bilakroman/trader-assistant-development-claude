"""The market structure module on the approved synthetic sets 1-6 and 10 (AC-I7-05, AC-I7-06, NC-I7-02)."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from domain.candle import Candle
from domain.market_structure.markers import MarkerAction, MarkerEvent
from domain.market_structure.market_structure import MarketStructure
from domain.market_structure.pairs import Internal
from domain.market_structure.threshold import FixedThreshold
from domain.market_structure.timeframe_markup import MarkupState, TimeframeMarkup
from domain.market_structure.values import Side
from domain.timeframe import Timeframe

SETS_DIR = Path(__file__).parent.parent / "market_structure_sets"
SINGLE_TIMEFRAME_SETS = [
    "01-first-trend-down",
    "02-first-trend-up",
    "03-trend-break-and-back",
    "04-erasing",
    "05-moves-inside-candle",
    "06-original-scheme",
]
STORAGE_SET = "10-storage-and-events"
MINUTE_FORMAT = "%Y-%m-%dT%H:%M"
INSTRUMENT = "EURUSD"


@dataclass(frozen=True)
class Version:
    """One row of `candles.csv`: a candle version and the minute it was produced in."""

    step: int
    candle: Candle
    minute: datetime


def _parse_minute(text: str) -> datetime:
    return datetime.strptime(text, MINUTE_FORMAT).replace(tzinfo=UTC)


def _load_versions(set_id: str) -> list[Version]:
    versions: list[Version] = []
    with (SETS_DIR / set_id / "candles.csv").open(newline="") as handle:
        for row in csv.DictReader(handle):
            step = int(row["step"])
            candle = Candle(
                instrument=INSTRUMENT,
                timeframe=row["timeframe"],
                open_time=_parse_minute(row["open_time"]),
                open=Decimal(row["open"]),
                high=Decimal(row["high"]),
                low=Decimal(row["low"]),
                close=Decimal(row["close"]),
                is_closed=row["is_closed"] == "true",
                sequence=step,
            )
            versions.append(Version(step, candle, _parse_minute(row["minute"])))
    return versions


def _load_json(set_id: str, name: str) -> dict[str, Any]:
    with (SETS_DIR / set_id / name).open() as handle:
        loaded: dict[str, Any] = json.load(handle)
    return loaded


def _markup(set_id: str, timeframe: str) -> TimeframeMarkup:
    threshold = _load_json(set_id, "set.json")["thresholds"][timeframe]["value"]
    return TimeframeMarkup(Timeframe(timeframe), FixedThreshold(Decimal(threshold)))


def _text(value: datetime) -> str:
    return value.strftime(MINUTE_FORMAT)


def _point(price: Decimal | None, minute: datetime | None) -> dict[str, str] | None:
    if price is None or minute is None:
        return None
    return {"price": str(price), "minute": _text(minute)}


def _final_of(markup: TimeframeMarkup) -> dict[str, Any]:
    state: MarkupState = markup.state()
    levels = state.levels
    liquidity = state.liquidity
    final: dict[str, Any] = {
        "live_highs": [
            {"price": str(level.price), "minute": _text(level.minute)}
            for level in markup.live_levels(Side.HIGH)
        ],
        "live_lows": [
            {"price": str(level.price), "minute": _text(level.minute)}
            for level in markup.live_levels(Side.LOW)
        ],
        "erased": [
            {
                "side": level.side.value,
                "price": str(level.price),
                "minute": _text(level.minute),
                "kind": level.erase_kind.value,
            }
            for level in levels
            if level.erase_kind is not None
        ],
        "trend": None,
        "external": None,
        "internal": None,
        "candidate": None,
        "pairs": [],
    }
    if liquidity is None:
        return final
    final["trend"] = liquidity.trend.value
    final["external"] = _point(liquidity.external.price, liquidity.external.minute)
    final["candidate"] = (
        None if liquidity.candidate is None else _point(liquidity.candidate.price, liquidity.candidate.minute)
    )
    if liquidity.internals:
        last = liquidity.internals[-1].point
        final["internal"] = _point(last.price, last.minute)
    final["pairs"] = _pairs_of(markup, liquidity.internals)
    return final


def _pairs_of(markup: TimeframeMarkup, internals: tuple[Internal, ...]) -> list[dict[str, Any]]:
    pairs: list[dict[str, Any]] = [
        {
            "internal": str(pair.internal.point.price),
            "internal_minute": _text(pair.internal.point.minute),
            "external": str(pair.external.price),
            "external_minute": _text(pair.external.minute),
            "closed": True,
        }
        for pair in markup.closed_pairs()
    ]
    if len(internals) > len(pairs):
        open_internal = internals[-1].point
        pairs.append(
            {
                "internal": str(open_internal.price),
                "internal_minute": _text(open_internal.minute),
                "external": None,
                "external_minute": None,
                "closed": False,
            }
        )
    return pairs


def _sorted_erased(final: dict[str, Any]) -> list[dict[str, str]]:
    erased: list[dict[str, str]] = final["erased"]
    return sorted(erased, key=lambda item: (item["minute"], item["side"], item["price"]))


def _assert_final(actual: dict[str, Any], expected: dict[str, Any]) -> None:
    for key in ("live_highs", "live_lows", "trend", "external", "internal", "candidate", "pairs"):
        assert actual[key] == expected[key], key
    assert _sorted_erased(actual) == _sorted_erased(expected)


def _event_record(event: MarkerEvent) -> dict[str, str]:
    return {
        "marker_id": event.marker_id,
        "action": event.action.value,
        "timeframe": event.timeframe.value,
        "minute": _text(event.minute),
        "text": event.text,
    }


class TestSingleTimeframeSets:
    """Sets 1-6: the markup of one timeframe, version by version."""

    @pytest.mark.parametrize("set_id", SINGLE_TIMEFRAME_SETS)
    def test_changes_of_every_version_and_final_state(self, set_id: str) -> None:
        versions = _load_versions(set_id)
        expected = _load_json(set_id, "expected.json")
        markups = {
            timeframe: _markup(set_id, timeframe) for timeframe in {v.candle.timeframe for v in versions}
        }

        for version, expected_step in zip(versions, expected["steps"], strict=True):
            assert expected_step["step"] == version.step
            changes = markups[version.candle.timeframe].on_version(version.candle, version.minute)
            actual = [dict(change.describe()) for change in changes]
            assert actual == expected_step["changes"], f"step {version.step}"

        for timeframe, markup in markups.items():
            _assert_final(_final_of(markup), expected["final"][timeframe])


class TestStorageAndEventsSet:
    """Set 10: H1, M5, M3 together, the marker events and the storage of M5 and M3."""

    def test_changes_events_and_final_state(self) -> None:
        versions = _load_versions(STORAGE_SET)
        expected = _load_json(STORAGE_SET, "expected.json")
        markups = {tf: _markup(STORAGE_SET, tf) for tf in ("H1", "M5", "M3")}
        structure = MarketStructure(markups["H1"], markups["M5"], markups["M3"])
        shown: dict[str, set[str]] = {"H1": set(), "M5": set(), "M3": set()}

        for version, expected_step in zip(versions, expected["steps"], strict=True):
            update = structure.on_version(version.candle, version.minute)
            changes = [dict(change.describe()) for change in update.changes]
            events = [_event_record(event) for event in update.markers]
            assert changes == expected_step["changes"], f"step {version.step} changes"
            assert events == expected_step["events"], f"step {version.step} events"
            for event in update.markers:
                _track(shown[event.timeframe.value], event)

        for timeframe, markup in markups.items():
            final = _final_of(markup)
            _assert_final(final, expected["final"][timeframe])
            assert sorted(shown[timeframe]) == expected["final"][timeframe]["markers_shown"]


def _track(shown: set[str], event: MarkerEvent) -> None:
    if event.action is MarkerAction.HIDE:
        shown.discard(event.marker_id)
        return
    shown.add(event.marker_id)
