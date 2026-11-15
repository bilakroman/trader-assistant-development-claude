"""REST, WebSocket and failure-handling checks: AC-I1-06, 11 and NC-I1-01 to 05."""

from __future__ import annotations

import json
import re
import time

from acceptance.browser import BrowserSession
from acceptance.config import DeployDefaults, Settings
from acceptance.contracts import ContractValidator
from acceptance.history import HistoryQuery
from acceptance.hostfacts import HostFacts
from acceptance.jsontypes import JsonObject
from acceptance.observations import ObservationStore
from acceptance.polling import Poller
from acceptance.polling_http import HealthProbe
from acceptance.rest import CandleApi
from acceptance.stages import NC02_FILE, NC03_FILE, SNAPSHOT_FILE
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


def test_NC_I1_01(settings: Settings, validator: ContractValidator) -> None:
    """GET /api/v1/candles without instrument is 400 problem+json with VALIDATION_FAILED."""
    for source, base_url in (("rest:gateway", settings.gateway_url), ("rest:web", settings.web_url)):
        response = CandleApi(base_url, validator, source).candles({"timeframe": "M1"})
        assert response.status_code == 400, f"{source}: status {response.status_code}"
        assert response.content_type.startswith(PROBLEM_MEDIA_TYPE), f"{source}: {response.content_type}"
        assert response.body["code"] == "VALIDATION_FAILED", response.body


def test_NC_I1_02(host_facts: HostFacts, observations: ObservationStore, settings: Settings) -> None:
    """With market-data stopped the gateway answers 502 UPSTREAM_UNAVAILABLE, retryable, and stays alive."""
    assert host_facts.operation("nc02-stop").exit_code == 0, "could not stop market-data"
    probes: list[JsonObject] = observations.read(NC02_FILE)
    assert probes, "no probes were recorded"
    for probe in probes:
        assert "violation" not in probe, probe["violation"]
        assert probe["status"] == 502, f"via {probe['via']}: status {probe['status']}"
        assert str(probe["content_type"]).startswith(PROBLEM_MEDIA_TYPE), probe["content_type"]
        assert probe["body"]["code"] == "UPSTREAM_UNAVAILABLE", probe["body"]
        assert probe["body"]["retryable"] is True, probe["body"]
    assert HealthProbe(f"{settings.gateway_url}/health/live").is_ok(), (
        "the gateway does not answer /health/live"
    )
    before = host_facts.text("nc02-gateway-before.txt").strip()
    after = host_facts.text("nc02-gateway-after.txt").strip()
    assert before == after and "running=true" in after, f"gateway state changed: {before!r} -> {after!r}"


def test_NC_I1_03(host_facts: HostFacts, observations: ObservationStore) -> None:
    """Malformed messages are logged with topic and offset, skipped, and processing goes on."""
    record = observations.read(NC03_FILE)
    assert len(record["candle_sequences_after"]) >= 2, "the gateway delivered no valid candle afterwards"
    assert record["candle_sequences_after"] == sorted(set(record["candle_sequences_after"])), (
        "candle sequences do not grow"
    )
    assert record["event_ids_after"], "strategy-execution published no event afterwards"
    for service in ("strategy-execution", "gateway"):
        error_lines = _error_lines(host_facts.text(f"nc03-{service}.log"))
        for published in record["published"]:
            offset = str(published["offset"])
            matching = [
                line
                for line in error_lines
                if record["topic"] in line and re.search(rf"(?<![0-9]){offset}(?![0-9])", line)
            ]
            assert matching, (
                f"{service} logged no error with {record['topic']} and offset {offset} ({published['kind']})"
            )


def _error_lines(log: str) -> list[str]:
    lines = []
    for line in log.splitlines():
        try:
            entry = json.loads(line[line.index("{") :])
        except ValueError:
            continue
        if isinstance(entry, dict) and str(entry.get("level", "")).lower() == "error":
            lines.append(json.dumps(entry))
    return lines


def test_NC_I1_04(settings: Settings, validator: ContractValidator, history: HistoryQuery) -> None:
    """Invalid frames are answered with an error frame and the connection stays open."""
    with WebSocketSession(settings.websocket_url, validator, "ws:nc04") as socket:
        for text in INVALID_FRAMES:
            socket.send_unvalidated(text)
            frame = Poller(0.05).until(
                lambda: socket.receive(FRAME_WAIT_S), FRAME_TIMEOUT_S, f"an answer to {text!r}"
            )
            assert frame.type == "error", f"{text!r} was answered with {frame.message}"
        assert socket.is_alive(), "the connection did not stay open"
        socket.subscribe("candles", history.instrument, history.timeframe)
        answer = Poller(0.05).until(
            lambda: socket.receive(FRAME_WAIT_S), FRAME_TIMEOUT_S, "the subscribed frame"
        )
        assert answer.type == "subscribed", answer.message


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


def test_NC_I1_05(host_facts: HostFacts, settings: Settings) -> None:
    """After the run process is killed the container is not ready, nothing restarts, others stay healthy."""
    assert host_facts.operation("nc05-kill").exit_code == 0, "the run process could not be killed"
    samples = [
        line.split("|") for line in host_facts.text("nc05-samples.log").splitlines() if line.count("|") == 3
    ]
    assert samples, "no observations"
    assert any(s[1] == RUN_SERVICE and s[3] == "unhealthy" for s in samples), (
        "the container never reported unhealthy"
    )
    assert all(s[2] == "running" for s in samples if s[1] == RUN_SERVICE), (
        "the container stopped or restarted"
    )
    for service in BACKEND_SERVICES:
        states = {(s[2], s[3]) for s in samples if s[1] == service}
        assert states == {("running", "healthy")}, f"{service}: {states}"
    revived = [line for line in host_facts.text("nc05-procs.log").splitlines() if _is_run_process(line)]
    assert not revived, f"a run process is alive again: {revived[:2]}"
    assert host_facts.text("nc05-strategy-before.txt") == host_facts.text("nc05-strategy-after.txt"), (
        "restarted"
    )
    assert not HealthProbe(f"{settings.strategy_execution_url}/health/ready").is_ok(), (
        "readiness still reports ready"
    )


def _is_run_process(line: str) -> bool:
    """A line `timestamp|pid ppid command` of a child of the main process that is not the resource tracker."""
    parts = line.split("|", 1)[1].split(None, 2) if "|" in line else []
    return len(parts) == 3 and parts[1] == "1" and "resource_tracker" not in parts[2]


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
