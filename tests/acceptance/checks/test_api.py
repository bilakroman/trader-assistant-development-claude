"""REST, WebSocket and failure-handling checks: AC-I1-06, 11 and NC-I1-01 to 05."""

from __future__ import annotations

import time

from acceptance.browser import BrowserSession
from acceptance.config import DeployDefaults, Settings
from acceptance.contracts import ContractValidator
from acceptance.history import HistoryQuery
from acceptance.jsontypes import JsonObject
from acceptance.observations import ObservationStore
from acceptance.rest import CandleApi
from acceptance.stages import SNAPSHOT_FILE
from acceptance.websocket import WebSocketSession

HISTORY_CANDLES = 300
PRICE_FIELDS = ("open_time", "open", "high", "low", "close")
PROBLEM_MEDIA_TYPE = "application/problem+json"
FRAME_WAIT_S = 0.5
FRAME_TIMEOUT_S = 5.0
INVALID_FRAMES = ("this is not json", '{"hello": "world"}', '{"action": "explode", "subscription": {}}')
# AC-I1-11
RESTART_CANDLE_INTERVAL_MS = 1000
RESTART_HISTORY_CANDLES = 100
PACE_CANDLES = 10
PACE_TOLERANCE = 0.2
PACE_FACTOR_LIMIT = 0.6
PACE_TIMEOUT_INTERVALS = 20
PAGE_LOAD_BUDGET_S = 10.0
# NC-I1-05
BACKEND_SERVICES = ("kafka", "market-data", "gateway", "web")
RUN_SERVICE = "strategy-execution"


def _prices(items: list[JsonObject]) -> list[tuple[str, ...]]:
    return [tuple(str(item[field]) for field in PRICE_FIELDS) for item in items]


def test_AC_I1_06(
    settings: Settings, validator: ContractValidator, observations: ObservationStore, history: HistoryQuery
) -> None:
    """After make down && make up the first 300 candles are identical to those before."""
    before: list[JsonObject] = observations.read(SNAPSHOT_FILE)["items"]
    after = (
        CandleApi(settings.web_url, validator, "rest:web")
        .candles(history.first_candles(HISTORY_CANDLES))
        .items
    )
    assert len(before) == len(after) == HISTORY_CANDLES, (len(before), len(after))
    differing = [i for i, (a, b) in enumerate(zip(_prices(before), _prices(after), strict=True)) if a != b]
    assert not differing, f"candles differ at positions {differing[:10]}"


def test_AC_I1_11(
    settings: Settings,
    validator: ContractValidator,
    deploy_defaults: DeployDefaults,
    observations: ObservationStore,
    history: HistoryQuery,
) -> None:
    """Interval 1000 ms, seed 7, 100 history candles: double pace, other history, >= 100 candles shown."""
    assert settings.candle_interval_ms == RESTART_CANDLE_INTERVAL_MS, (
        "the restart settings did not reach the checks"
    )
    baseline_s = int(deploy_defaults.value("GENERATOR_CANDLE_INTERVAL_MS")) / 1000
    pace_s = _measure_pace(settings, validator, history)
    expected_s = settings.candle_interval_s
    assert abs(pace_s - expected_s) <= PACE_TOLERANCE * expected_s, (
        f"a candle every {pace_s:.2f} s, expected {expected_s} s"
    )
    assert pace_s <= PACE_FACTOR_LIMIT * baseline_s, (
        f"pace {pace_s:.2f} s is not twice as fast as {baseline_s} s"
    )
    seed_42: list[JsonObject] = observations.read(SNAPSHOT_FILE)["items"]
    now = (
        CandleApi(settings.web_url, validator, "rest:web")
        .candles(history.first_candles(RESTART_HISTORY_CANDLES))
        .items
    )
    assert len(now) == RESTART_HISTORY_CANDLES, f"{len(now)} history candles"
    identical = sum(
        a == b for a, b in zip(_prices(now), _prices(seed_42[:RESTART_HISTORY_CANDLES]), strict=True)
    )
    assert identical < RESTART_HISTORY_CANDLES, "the history is identical to the one of seed 42"
    with BrowserSession(settings.web_url, validator) as browser:
        page = browser.new_chart_page()
        page.open()
        page.wait_until(
            lambda s: s.candle_count >= RESTART_HISTORY_CANDLES, PAGE_LOAD_BUDGET_S, "100 candles"
        )
        page.traffic.verify()


def _measure_pace(settings: Settings, validator: ContractValidator, history: HistoryQuery) -> float:
    """Average seconds between the first versions of consecutive candles, over PACE_CANDLES candles."""
    first_seen: dict[str, float] = {}
    deadline = time.monotonic() + PACE_TIMEOUT_INTERVALS * settings.candle_interval_s
    with WebSocketSession(settings.websocket_url, validator, "ws:ac11") as socket:
        socket.subscribe("candles", history.instrument, history.timeframe)
        while len(first_seen) < PACE_CANDLES and time.monotonic() < deadline:
            frame = socket.receive(FRAME_WAIT_S)
            if frame is not None and frame.type == "candle":
                first_seen.setdefault(frame.message["payload"]["open_time"], frame.received_at)
    assert len(first_seen) >= PACE_CANDLES, f"only {len(first_seen)} candles within the timeout"
    arrivals = sorted(first_seen.values())[1:]  # the first candle is joined in the middle of its interval
    return (arrivals[-1] - arrivals[0]) / (len(arrivals) - 1)
