"""Run life cycle checks: AC-I2-06, 07, 08, 09 and NC-I2-04, 05, 06, 07."""

from __future__ import annotations

import time
import uuid

from acceptance.account import SecretFiles, ThrowawayAccount
from acceptance.bridge import HostBridge
from acceptance.browser import BrowserSession, ChartPage
from acceptance.collector import FrameCollector
from acceptance.config import Settings
from acceptance.contracts import ContractKind, ContractValidator
from acceptance.history import HistoryQuery
from acceptance.jsontypes import JsonObject
from acceptance.kafka import TopicTap, ValidatedView
from acceptance.observability import GrafanaClient
from acceptance.polling import Poller
from acceptance.polling_http import HealthProbe
from acceptance.rabbit import (
    COMMANDS_EXCHANGE,
    COMMANDS_KEY,
    DEAD_LETTER_QUEUE,
    MALFORMED_COMMAND,
    AmqpClient,
    RabbitManagement,
)
from acceptance.rest import CandleApi, GatewayApi
from acceptance.runs import INSTRUMENT, RunApi, parse_time

PAGE_LOAD_BUDGET_S = 10.0
HISTORY_CANDLES = 300
BRIDGE_TIMEOUT_S = 600.0
STATE_TIMEOUT_S = 10.0
M5_CANDLES_OBSERVED = 6
M1_PER_M5 = 5
EVENT_EVERY = 5
EVENTS_TOPIC = "strategy.events.v1"
EVENT_WAIT_S = 120.0
NEXT_MARKER_CANDLES = 5
LOG_WINDOW_S = 300.0
START_SETTLE_S = 130.0


def _open(browser: BrowserSession) -> ChartPage:
    page = browser.new_chart_page()
    page.open()
    page.wait_for(
        lambda s: s.candle_count >= HISTORY_CANDLES and s.connection_status == "connected",
        PAGE_LOAD_BUDGET_S,
        "the chart",
    )
    return page


def _times(events: list[JsonObject]) -> list[str]:
    return [str(e["event_time"]) for e in events if e["type"] == "MARKER"]


def test_AC_I2_06(settings: Settings, validator: ContractValidator, api: GatewayApi, runs: RunApi) -> None:
    """The run starts on M5 and publishes an event on every fifth closed M5 candle; a second start is 409."""
    interval_s = settings.candle_interval_s
    runs.ensure_stopped()
    cookie = api.cookie or ""
    with (
        BrowserSession(settings.web_url, validator) as browser,
        FrameCollector(
            settings.websocket_url, validator, cookie, [("candles", INSTRUMENT, "M5")], "ws:ac06"
        ) as collector,
    ):
        page = _open(browser)
        clicked = time.monotonic()
        page.click("run-start")
        page.wait_for(lambda s: s.run_state in ("starting", "running"), STATE_TIMEOUT_S, "starting")
        assert page.state().start_disabled, "run-start is not disabled while the run is active"
        running = page.wait_for(lambda s: s.run_state == "running", STATE_TIMEOUT_S, "running")
        running_seen = time.monotonic()
        assert running_seen - clicked <= STATE_TIMEOUT_S, "the run needed more than 10 s to run"
        run_id = running.run_id
        run = runs.get(run_id)
        started_wall = parse_time(str(run["started_at"])).timestamp()
        assert run["timeframe"] == "M5", f"the run's timeframe is {run['timeframe']} (D-047)"
        assert page.state().start_disabled
        deadline = time.monotonic() + M5_CANDLES_OBSERVED * M1_PER_M5 * interval_s + EVENT_WAIT_S
        stored = Poller(1.0).until(
            lambda: (
                ev
                if len(ev := runs.events(run_id)) >= 1 and _closed(collector) >= M5_CANDLES_OBSERVED
                else None
            ),
            deadline - time.monotonic(),
            "six closed M5 candles and the first event",
        )
        closed_before_start = len(
            {
                f.message["payload"]["open_time"]
                for f in collector.frames("candle")
                if f.message["payload"]["is_closed"] and f.received_wall < started_wall
            }
        )
        closed = sorted(
            {
                f.message["payload"]["open_time"]
                for f in collector.frames("candle")
                if f.message["payload"]["is_closed"]
            }
        )
        assert [int(e["sequence"]) for e in stored] == list(range(1, len(stored) + 1)), "gaps in the sequence"
        assert all(e["details"]["timeframe"] == "M5" for e in stored), "an event is not on M5"
        for position, event in enumerate(stored):
            index = closed.index(str(event["event_time"])) if str(event["event_time"]) in closed else None
            assert index is not None, (
                f"event_time {event['event_time']} is not a closed M5 candle seen after the start"
            )
            expected = EVENT_EVERY * (position + 1) - 1
            # Candles that closed before the executor consumed (at most those before started_at) are not
            # counted by the run; one closed between its subscription and started_at is counted by both.
            lowest, highest = expected + max(closed_before_start - 1, 0), expected + closed_before_start
            assert lowest <= index <= highest, f"event {position + 1} is on closed candle #{index + 1}"
        page.wait_for(
            lambda s: list(s.marker_times) == _times(runs.events(run_id)),
            STATE_TIMEOUT_S,
            "marker-times equal to the events",
        )
        second = api.call("POST", "/api/v1/runs", json_body={"instrument": INSTRUMENT})
        assert (second.status_code, second.body["code"]) == (409, "CONFLICT"), second.body
        page.traffic.verify()


def _closed(collector: FrameCollector) -> int:
    return len(
        {
            f.message["payload"]["open_time"]
            for f in collector.frames("candle")
            if f.message["payload"]["is_closed"]
        }
    )


def test_AC_I2_07(settings: Settings, validator: ContractValidator, runs: RunApi) -> None:
    """Stop shows stopping then stopped, publishes nothing more, keeps markers; the next run starts clean."""
    interval_s = settings.candle_interval_s
    old = runs.ensure_running(minimum_events=0)
    old_id = str(old["run_id"])
    tap = TopicTap(settings.kafka_bootstrap, EVENTS_TOPIC, from_beginning=False)
    tap.start()
    try:
        view = ValidatedView(tap, ContractKind.STRATEGY_EVENT_MESSAGE, validator)
        with BrowserSession(settings.web_url, validator) as browser:
            page = _open(browser)
            page.wait_for(
                lambda s: s.run_id == old_id and s.run_state == "running", STATE_TIMEOUT_S, "the run"
            )
            page.click("run-stop")
            page.wait_for(lambda s: s.run_state in ("stopping", "stopped"), STATE_TIMEOUT_S, "stopping")
            page.wait_for(lambda s: s.run_state == "stopped", STATE_TIMEOUT_S, "stopped")
            seen_at_stop = len(view.refresh())
            time.sleep(6 * interval_s)
            late = [m for m in view.refresh()[seen_at_stop:] if m.payload["run_id"] == old_id]
            assert not late, f"{len(late)} events of the stopped run were published after 'stopped'"
            stored = runs.events(old_id)
            page.wait_for(
                lambda s: list(s.marker_times) == _times(stored), STATE_TIMEOUT_S, "the stopped run's markers"
            )
            page.click("run-start")
            started = page.wait_for(
                lambda s: s.run_id not in ("", old_id) and s.run_state in ("starting", "running"),
                STATE_TIMEOUT_S,
                "a new run",
            )
            assert started.marker_times == (), f"the new run shows old markers: {started.marker_times}"
            new_id = started.run_id
            first = Poller(1.0).until(
                lambda: runs.events(new_id) or None, EVENT_WAIT_S, "the first event of the new run"
            )
            assert first[0]["sequence"] == 1, first[0]
            page.wait_for(
                lambda s: list(s.marker_times) == _times(runs.events(new_id)),
                STATE_TIMEOUT_S,
                "only its own markers",
            )
            page.traffic.verify()
    finally:
        tap.stop()


def test_AC_I2_08(settings: Settings, validator: ContractValidator, runs: RunApi) -> None:
    """A reload restores the markers of the active and of the stopped run without duplicates."""
    interval_s = settings.candle_interval_s
    run = runs.ensure_running(minimum_events=2)
    run_id = str(run["run_id"])
    with BrowserSession(settings.web_url, validator) as browser:
        page = _open(browser)
        before = _times(runs.events(run_id))
        page.wait_for(
            lambda s: list(s.marker_times) == _times(runs.events(run_id)), STATE_TIMEOUT_S, "markers"
        )
        page.reload()
        after = page.wait_for(
            lambda s: s.candle_count >= HISTORY_CANDLES and len(s.marker_times) >= len(before),
            PAGE_LOAD_BUDGET_S,
            "markers after reload",
        )
        assert len(set(after.marker_times)) == len(after.marker_times), f"duplicates: {after.marker_times}"
        page.wait_for(
            lambda s: list(s.marker_times) == _times(runs.events(run_id)),
            STATE_TIMEOUT_S,
            "markers equal to stored events",
        )
        count = len(page.state().marker_times)
        window_s = NEXT_MARKER_CANDLES * M1_PER_M5 * interval_s + 20.0
        page.wait_for(lambda s: len(s.marker_times) > count, window_s, "a new marker within five candles")
        page.click("run-stop")
        page.wait_for(lambda s: s.run_state == "stopped", STATE_TIMEOUT_S, "stopped")
        page.reload()
        page.wait_for(
            lambda s: s.run_state == "stopped" and s.candle_count >= HISTORY_CANDLES,
            PAGE_LOAD_BUDGET_S,
            "the stopped run",
        )
        page.wait_for(
            lambda s: list(s.marker_times) == _times(runs.events(run_id)),
            STATE_TIMEOUT_S,
            "markers equal to the stopped run's events",
        )
        page.traffic.verify()


def test_AC_I2_09(
    settings: Settings,
    validator: ContractValidator,
    runs: RunApi,
    bridge: HostBridge,
    history: HistoryQuery,
    account: ThrowawayAccount,
) -> None:
    """After make down && make up the history is identical, the run is stopped and no event is lost."""
    run = runs.ensure_running(minimum_events=2)
    run_id = str(run["run_id"])
    tap = TopicTap(settings.kafka_bootstrap, EVENTS_TOPIC, from_beginning=True)
    tap.start()
    try:
        view = ValidatedView(tap, ContractKind.STRATEGY_EVENT_MESSAGE, validator)
        candles = CandleApi(settings.web_url, validator, "rest:web")
        first_before = candles.candles(history.first_candles(HISTORY_CANDLES)).items
        newest_before = candles.candles(history.latest_candles()).items[-1]["open_time"]

        def count() -> int:
            return len([m for m in view.refresh() if m.payload["run_id"] == run_id])

        baseline = count()
        Poller(0.5).until(
            lambda: True if count() > baseline else None,
            EVENT_WAIT_S,
            "a fresh event just before the restart",
        )
        published = count()
        bridge.request("ac09-restart", BRIDGE_TIMEOUT_S)
    finally:
        tap.stop()
    api = GatewayApi(settings.web_url, validator, "rest:web")
    assert api.login(account).status_code == 200
    candles_after = CandleApi(settings.web_url, validator, "rest:web", api.cookie)
    first_after = candles_after.candles(history.first_candles(HISTORY_CANDLES)).items
    assert first_after == first_before, "the first 300 M1 candles changed across the restart"
    newest_after = candles_after.candles(history.latest_candles()).items[-1]["open_time"]
    assert parse_time(newest_after) > parse_time(newest_before), (
        f"{newest_after} is not later than {newest_before}"
    )
    after_runs = RunApi(api)
    stopped = Poller(1.0).until(
        lambda: r if (r := after_runs.get(run_id))["state"] == "stopped" else None,
        60.0,
        "the former run to be stopped",
    )
    assert stopped["state_reason"] in ("executor_restarted", "shutdown"), stopped
    with BrowserSession(settings.web_url, validator) as browser:
        page = browser.new_chart_page()
        page.open()
        page.wait_for(
            lambda s: s.run_state == "stopped" and s.run_id == run_id, PAGE_LOAD_BUDGET_S, "the stopped run"
        )
        page.wait_for(
            lambda s: list(s.marker_times) == _times(after_runs.events(run_id)),
            30.0,
            "marker-times equal to the stored events",
        )
        page.traffic.verify()
    Poller(1.0).until(
        lambda: True if len(after_runs.events(run_id)) == published else None,
        90.0,
        f"{published} stored events",
    )


def test_NC_I2_04(settings: Settings, validator: ContractValidator, runs: RunApi, bridge: HostBridge) -> None:
    """A killed run process fails the run with process_exited within 10 s; the executor stays healthy."""
    run = runs.ensure_running(minimum_events=1)
    run_id = str(run["run_id"])
    with BrowserSession(settings.web_url, validator) as browser:
        page = _open(browser)
        markers = page.wait_for(
            lambda s: s.run_state == "running" and len(s.marker_times) >= 1, STATE_TIMEOUT_S, "markers"
        ).marker_times
        bridge.request("nc04-kill", BRIDGE_TIMEOUT_S)
        failed = page.wait_for(lambda s: s.run_state == "failed", STATE_TIMEOUT_S, "the run to fail")
        assert failed.run_reason == "process_exited", failed.run_reason
        assert failed.marker_times == markers, "the markers disappeared"
        assert runs.get(run_id)["state_reason"] == "process_exited"
        assert HealthProbe(f"{settings.strategy_execution_url}/health/ready").is_ok(), (
            "strategy-execution is not ready"
        )
        page.wait_for(lambda s: not s.start_disabled, STATE_TIMEOUT_S, "start enabled")
        page.click("run-start")
        page.wait_for(lambda s: s.run_state == "running" and s.run_id != run_id, 30.0, "a new run to run")
        page.traffic.verify()


def test_NC_I2_05(settings: Settings, validator: ContractValidator, runs: RunApi, bridge: HostBridge) -> None:
    """Live markers keep coming while the worker is down; afterwards every event is stored exactly once."""
    interval_s = settings.candle_interval_s
    run = runs.ensure_running(minimum_events=1)
    run_id = str(run["run_id"])
    tap = TopicTap(settings.kafka_bootstrap, EVENTS_TOPIC, from_beginning=True)
    tap.start()
    try:
        view = ValidatedView(tap, ContractKind.STRATEGY_EVENT_MESSAGE, validator)
        with BrowserSession(settings.web_url, validator) as browser:
            page = _open(browser)
            page.wait_for(
                lambda s: list(s.marker_times) == _times(runs.events(run_id)), STATE_TIMEOUT_S, "markers"
            )
            markers_before = len(page.state().marker_times)
            bridge.request("nc05-stop-worker", BRIDGE_TIMEOUT_S)
            stopped_at = time.monotonic()
            try:
                page.wait_for(
                    lambda s: len(s.marker_times) > markers_before,
                    EVENT_WAIT_S,
                    "a live marker while the worker is down",
                )
                remaining = 10 * interval_s - (time.monotonic() - stopped_at)
                if remaining > 0:
                    time.sleep(remaining)
            finally:
                bridge.request("nc05-start-worker", BRIDGE_TIMEOUT_S)
            page.traffic.verify()
        published = sorted(
            int(m.payload["sequence"]) for m in view.refresh() if m.payload["run_id"] == run_id
        )

        def stored_sequences() -> list[int] | None:
            sequences = [int(e["sequence"]) for e in runs.events(run_id)]
            return sequences if len(sequences) >= len(published) else None

        sequences = Poller(1.0).until(stored_sequences, 90.0, "the worker to catch up")
        assert sequences == list(range(1, len(published) + 1)), f"stored {sequences}, published {published}"
    finally:
        tap.stop()


def test_NC_I2_06(
    settings: Settings,
    validator: ContractValidator,
    runs: RunApi,
    secret_files: SecretFiles,
    grafana: GrafanaClient,
) -> None:
    """A malformed command is dead-lettered and logged; the next valid command is processed."""
    runs.ensure_stopped()
    admin = RabbitManagement(
        settings.rabbitmq_management_url, "admin", secret_files.read("rabbitmq_admin_password")
    )
    marker = uuid.uuid4().hex
    payload = f"{MALFORMED_COMMAND} {marker}"
    AmqpClient(
        settings.rabbitmq_amqp_host,
        "strategy-management",
        secret_files.read("rabbitmq_strategy_management_password"),
    ).publish_raw(COMMANDS_EXCHANGE, COMMANDS_KEY, payload.encode())

    def dead_lettered() -> bool | None:
        messages = admin.queue_messages(DEAD_LETTER_QUEUE, requeue=True)
        return True if any(marker in str(m["payload"]) for m in messages) else None

    Poller(1.0).until(dead_lettered, 30.0, "the malformed command in run.dead-letter")

    def logged() -> bool | None:
        for line in grafana.log_lines('{service="strategy-execution"}', LOG_WINDOW_S):
            entry = line.as_json()
            if entry and str(entry.get("level", "")).lower() == "error":
                return True
        return None

    Poller(2.0).until(logged, 60.0, "an error line of strategy-execution in Loki")
    started = runs.start()
    assert started.status_code == 202, started.body
    Poller(0.5).until(
        lambda: True if (r := runs.latest()) and r["state"] == "running" else None,
        30.0,
        "the next command to run",
    )


def test_NC_I2_07(settings: Settings, validator: ContractValidator, runs: RunApi, bridge: HostBridge) -> None:
    """With rabbitmq down for 5 s after the start the run reaches running or fails, never stays starting."""
    runs.ensure_stopped()
    with BrowserSession(settings.web_url, validator) as browser:
        page = _open(browser)
        previous = page.state().run_id
        page.click("run-start")
        try:
            bridge.request("nc07-stop-rabbitmq", BRIDGE_TIMEOUT_S)
            time.sleep(5.0)
        finally:
            bridge.request("nc07-start-rabbitmq", BRIDGE_TIMEOUT_S)
        settled = page.wait_for(
            lambda s: s.run_id not in ("", previous) and s.run_state not in ("starting", "none", ""),
            START_SETTLE_S,
            "the new run to leave starting",
        )
        assert settled.run_state in ("running", "failed"), settled.run_state
        if settled.run_state == "failed":
            assert settled.run_reason == "start_timeout", settled.run_reason
        page.traffic.verify()
    runs.ensure_stopped()
