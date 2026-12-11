"""Self-check of the data of the market structure sets; it reads the files and never imports the module."""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

SETS_DIR = Path(__file__).parent
SET_IDS = [
    "01-first-trend-down",
    "02-first-trend-up",
    "03-trend-break-and-back",
    "04-erasing",
    "05-moves-inside-candle",
    "06-original-scheme",
    "10-storage-and-events",
]
CSV_COLUMNS = ["step", "timeframe", "open_time", "minute", "open", "high", "low", "close", "is_closed"]
MINUTE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
CHANGE_FIELDS = {
    "level_fixed": {"side", "price", "minute"},
    "level_erased": {"side", "price", "minute", "kind"},
    "erase_kind_changed": {"side", "price", "minute", "kind"},
    "trend_set": {"direction"},
    "trend_break": {"direction"},
    "external_moved": {"price", "minute"},
    "internal_fixed": {"price", "minute"},
    "candidate_moved": {"price", "minute"},
    "candidate_reset": set(),
    "pair_opened": {"internal", "internal_minute"},
    "pair_closed": {"internal", "external", "internal_minute", "external_minute"},
}
EVENT_FIELDS = {"marker_id", "action", "timeframe", "minute", "text"}
MARKER_ACTIONS = {"create", "update", "hide"}
TIMEFRAMES = {"H1", "M5", "M3"}


@dataclass(frozen=True)
class Row:
    """One candle version of a set."""

    step: int
    timeframe: str
    open_time: str
    minute: str
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    is_closed: bool


def load_rows(set_id: str) -> list[Row]:
    with (SETS_DIR / set_id / "candles.csv").open(newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == CSV_COLUMNS
        return [
            Row(
                step=int(raw["step"]),
                timeframe=raw["timeframe"],
                open_time=raw["open_time"],
                minute=raw["minute"],
                open=Decimal(raw["open"]),
                high=Decimal(raw["high"]),
                low=Decimal(raw["low"]),
                close=Decimal(raw["close"]),
                is_closed=raw["is_closed"] == "true",
            )
            for raw in reader
        ]


def load_json(set_id: str, name: str) -> dict[str, Any]:
    with (SETS_DIR / set_id / name).open() as handle:
        data: dict[str, Any] = json.load(handle)
    return data


@pytest.mark.parametrize("set_id", SET_IDS)
def test_versions_are_numbered_and_formatted(set_id: str) -> None:
    rows = load_rows(set_id)
    digits = load_json(set_id, "set.json")["digits"]

    assert [row.step for row in rows] == list(range(1, len(rows) + 1))
    for row in rows:
        assert row.timeframe in TIMEFRAMES
        assert MINUTE_PATTERN.match(row.open_time) and MINUTE_PATTERN.match(row.minute)
        assert row.minute >= row.open_time
        for price in (row.open, row.high, row.low, row.close):
            assert price.as_tuple().exponent == -digits


@pytest.mark.parametrize("set_id", SET_IDS)
def test_each_version_covers_open_and_close(set_id: str) -> None:
    rows = load_rows(set_id)

    for row in rows:
        assert row.low <= min(row.open, row.close) and max(row.open, row.close) <= row.high, row.step


@pytest.mark.parametrize("set_id", SET_IDS)
def test_versions_of_a_candle_are_cumulative(set_id: str) -> None:
    rows = load_rows(set_id)
    out_of_order = set(load_json(set_id, "set.json").get("out_of_order_steps", []))
    seen: dict[tuple[str, str], Row] = {}

    for row in rows:
        key = (row.timeframe, row.open_time)
        previous = seen.get(key)
        if previous is not None:
            assert row.step in out_of_order or not previous.is_closed, row.step
            assert row.open == previous.open, row.step
            assert row.high >= previous.high and row.low <= previous.low, row.step
            assert row.minute >= previous.minute, row.step
        seen[key] = row


@pytest.mark.parametrize("set_id", SET_IDS)
def test_candles_follow_each_other(set_id: str) -> None:
    rows = load_rows(set_id)
    meta = load_json(set_id, "set.json")
    gaps = {(gap["timeframe"], gap["open_time"]) for gap in meta.get("gaps", [])}
    out_of_order = set(meta.get("out_of_order_steps", []))
    last: dict[str, Row] = {}

    for row in rows:
        if row.step in out_of_order:
            assert row.open_time < last[row.timeframe].open_time
            continue
        previous = last.get(row.timeframe)
        if previous is not None and row.open_time != previous.open_time:
            assert row.open_time > previous.open_time, row.step
            assert previous.is_closed, row.step
            if (row.timeframe, row.open_time) not in gaps:
                assert row.open == previous.close, row.step
        last[row.timeframe] = row


@pytest.mark.parametrize("set_id", SET_IDS)
def test_set_file_names_its_thresholds(set_id: str) -> None:
    meta = load_json(set_id, "set.json")

    assert meta["id"] == set_id
    assert set(meta["thresholds"]) == set(meta["timeframes"])
    for threshold in meta["thresholds"].values():
        assert Decimal(threshold["value"]) > 0 and threshold["reason"]


@pytest.mark.parametrize("set_id", SET_IDS)
def test_expected_markup_matches_the_versions(set_id: str) -> None:
    rows = load_rows(set_id)
    meta = load_json(set_id, "set.json")
    expected = load_json(set_id, "expected.json")

    assert expected["set"] == set_id
    assert [(step["step"], step["timeframe"]) for step in expected["steps"]] == [
        (row.step, row.timeframe) for row in rows
    ]
    assert sum(len(step["changes"]) for step in expected["steps"]) == meta["changes"]
    for step in expected["steps"]:
        for change in step["changes"]:
            assert set(change) - {"change"} == CHANGE_FIELDS[change["change"]], step["step"]
        for event in step.get("events", []):
            assert set(event) == EVENT_FIELDS and event["action"] in MARKER_ACTIONS, step["step"]
    assert set(expected["final"]) == set(meta["timeframes"])


@pytest.mark.parametrize("set_id", SET_IDS)
def test_dropped_versions_bring_no_change(set_id: str) -> None:
    meta = load_json(set_id, "set.json")
    expected = load_json(set_id, "expected.json")

    for step in expected["steps"]:
        if step["step"] in meta.get("out_of_order_steps", []):
            assert step["changes"] == []
