"""The generator scenario of the whole stack (AC-I3-15): the default configuration of deploy/.env.example.

Moved from the iteration 3 suite (checks/test_i2_infra.py, test_i2_chart.py, test_i2_runs.py, test_api.py, run
by run-regression.sh) with their pass conditions; the host steps of lib.sh are bridge operations of
sets/system/ops.sh. The parts of these checks that are about one service run in that service's set
(CATALOG.md).
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Iterator
from datetime import timedelta
from decimal import Decimal

import pytest

from acceptance.account import SecretFiles, ThrowawayAccount
from acceptance.bridge import HostBridge
from acceptance.browser import BrowserSession, ChartPage
from acceptance.config import Settings
from acceptance.contracts import ContractKind, ContractValidator, ValidationLedger
from acceptance.history import HistoryQuery
from acceptance.hostfacts import HostFacts
from acceptance.jsontypes import JsonObject
from acceptance.kafka import KafkaCredentials, KafkaPublisher, TopicTap, ValidatedView
from acceptance.observability import AuditLog, GrafanaClient, PrometheusClient
from acceptance.observations import ObservationStore
from acceptance.pagesync import ReloadedHistory
from acceptance.polling import Poller
from acceptance.portplan import PortPlan
from acceptance.rabbit import STATUS_QUEUE, AmqpClient
from acceptance.rest import SESSION_COOKIE, CandleApi, GatewayApi
from acceptance.runs import INSTRUMENT, RunApi, aggregate, parse_time
from acceptance.stackfacts import ProcessList, StackInspection
from acceptance.stages import RABBIT_DRAINED_FILE, SNAPSHOT_FILE, Stages

PAGE_LOAD_BUDGET_S = 10.0
HISTORY_CANDLES = 300
H1_HISTORY_CANDLES = 60
BRIDGE_TIMEOUT_S = 600.0
STATE_TIMEOUT_S = 10.0
SWITCH_TIMEOUT_S = 10.0
M1_PER_M5 = 5
M1_PER_M15 = 15
REST_LIMIT = 1000
CANDLE_WINDOW = {"M5": timedelta(minutes=5), "M15": timedelta(minutes=15)}
EVENTS_TOPIC = "strategy.events.v1"
EVENT_WAIT_S = 120.0
NEXT_MARKER_CANDLES = 5
START_SETTLE_S = 130.0
BROKER_DOWN_S = 5.0
RUN_START_TIMEOUT_S = 60.0
# Reconnection of strategy-management and strategy-execution after the broker is reachable again (NC-I2-07).
RECONNECT_MARGIN_S = 10.0
RECONNECT_TIMEOUT_S = 90.0
EQUAL_TO_REST_TIMEOUT_S = 15.0
UNAVAILABLE_AFTER_FAILURE_INTERVALS = 4
CLEARED_AFTER_HEALTHY_S = 20.0
WORKER_DOWN_INTERVALS = 10
LOOPBACK = "127.0.0.1"
LOG_WINDOW_S = 300.0
LOG_WAIT_S = 90.0
FIRST_EVENT_WAIT_S = 150.0
PROMETHEUS_WAIT_S = 90.0
MIN_TARGETS = 8
DASHBOARD = "Trader Assistant"
APPLICATION = (
    "market-data",
    "strategy-execution",
    "strategy-management",
    "strategy-management-worker",
    "strategy-outcomes",
    "strategy-outcomes-worker",
    "gateway",
    "web",
)
EXPECTED_SOURCES = (
    "kafka:market.candles.v1",
    "kafka:strategy.events.v1",
    "kafka:strategy.runs.v1",
    "rabbitmq:run.commands",
    "rabbitmq:run.status",
    "ws:browser-received",
    "ws:browser-sent",
    "rest:browser",
    "rest:web",
)
MARKER_EVENT_TYPE = "MARKER"
SYNTHETIC_SOURCE = "synthetic"
# AC-I1-11
OTHER_HISTORY_CANDLES = 100
PRICE_FIELDS = ("open_time", "open", "high", "low", "close")


def _open(browser: BrowserSession, *, capture_sockets: bool = False) -> ChartPage:
    page = browser.new_chart_page(capture_sockets=capture_sockets)
    page.open()
    page.wait_for(
        lambda s: s.candle_count >= HISTORY_CANDLES and s.connection_status == "connected",
        PAGE_LOAD_BUDGET_S,
        "the chart",
    )
    return page


def _times(events: list[JsonObject]) -> list[str]:
    return [str(e["event_time"]) for e in events if e["type"] == MARKER_EVENT_TYPE]


def _candles(api: GatewayApi, timeframe: str, limit: int) -> list[JsonObject]:
    reply = api.call(
        "GET",
        "/api/v1/candles",
        params={"instrument": INSTRUMENT, "timeframe": timeframe, "limit": str(limit)},
    )
    assert reply.status_code == 200, reply.body
    return reply.items


@pytest.fixture(scope="module", autouse=True)
def observed_stack(settings: Settings) -> Iterator[Stages]:
    """Before the scenario: the first 300 candles of seed 42 and the RabbitMQ observation queue (AC-I2-13)."""
    stages = Stages(settings)
    stages.snapshot_history()
    stages.rabbit_create()
    yield stages


@pytest.mark.kind("prod")
def test_AC_I2_14_ports_users_secrets_and_isolation(
    host_facts: HostFacts, settings: Settings, secret_files: SecretFiles, bridge: HostBridge
) -> None:
    """Ports, UIDs, secrets, Docker socket and per-account isolation of the stack and the repository."""
    bridge.perform("inspect", BRIDGE_TIMEOUT_S)
    bridge.perform("repository-scans", BRIDGE_TIMEOUT_S)
    bridge.perform("db-isolation", BRIDGE_TIMEOUT_S)
    plan = PortPlan.from_environment()
    inspection = StackInspection(host_facts.json("inspect.json"))
    for service, container in inspection.containers.items():
        published = container.published_ports
        assert {port for _, port in published} == plan.ports_of(service), (
            f"{service} publishes {published}, expected ports {plan.ports_of(service)}"
        )
        assert all(host_ip == LOOPBACK for host_ip, _ in published), f"{service}: {published}"
        assert not container.mounts_docker_socket, f"{service} mounts the Docker socket"
        if container.running:
            processes = ProcessList(host_facts.text(f"top-{service}.txt")).rows
            assert processes, f"no process list of {service}"
            assert all(row.uid != 0 for row in processes), f"{service} runs a root process: {processes}"
            assert any(row.pid == container.main_process_id for row in processes), (
                f"{service}: main process not listed"
            )
        else:
            assert re.match(r"^[1-9][0-9]*(:|$)", container.configured_user), (
                f"{service}: user {container.configured_user!r}"
            )
    assert "docker.sock" not in host_facts.text("compose-config.json"), (
        "the compose file refers to the Docker socket"
    )
    assert host_facts.operation("secrets").exit_code == 0, (
        "the secret scan of the working tree found something"
    )
    assert host_facts.operation("secrets-history").exit_code == 0, (
        "the secret scan of the git history found something"
    )
    assert host_facts.operation("secrets-canary").exit_code != 0, (
        "the secret scanner does not detect a planted secret"
    )
    isolation = host_facts.text("db-isolation.log")
    assert "own-database-ok" in isolation, f"market-data cannot open its own database:\n{isolation}"
    assert re.search(r"strategy_outcomes-denied: .*(denied|FATAL)", isolation, re.IGNORECASE), (
        f"market-data reached strategy_outcomes:\n{isolation}"
    )
    assert "strategy_outcomes-connected" not in isolation
    produced = None
    try:
        KafkaPublisher(
            settings.kafka_bootstrap,
            KafkaCredentials.of_account("strategy-outcomes", "kafka_strategy_outcomes_password"),
        ).publish("market.candles.v1", "EURUSD:M1", b"{}")
    except AssertionError as refused:
        produced = str(refused)
    assert produced is not None and "AUTHORIZATION" in produced.upper(), (
        f"strategy-outcomes could produce, or failed otherwise: {produced}"
    )
    host = settings.rabbitmq_amqp_host
    management = AmqpClient(
        host, "strategy-management", secret_files.read("rabbitmq_strategy_management_password")
    )
    execution = AmqpClient(
        host, "strategy-execution", secret_files.read("rabbitmq_strategy_execution_password")
    )
    assert management.can_read(STATUS_QUEUE), (
        "the control: strategy-management cannot read its own status queue"
    )
    assert not execution.can_read(STATUS_QUEUE), "strategy-execution can read strategy-management.status"


@pytest.mark.kind("prod")
def test_AC_I3_15_generator_mode_end_to_end(
    settings: Settings, validator: ContractValidator, api: GatewayApi, runs: RunApi
) -> None:
    """Generator mode end to end: synthetic data on the page with H1, a run's events stored and drawn."""
    run = runs.ensure_running(minimum_events=1)
    run_id = str(run["run_id"])
    with BrowserSession(settings.web_url, validator) as browser:
        page = _open(browser)
        page.wait_for(
            lambda s: s.synthetic_label_visible and s.data_source == SYNTHETIC_SOURCE,
            PAGE_LOAD_BUDGET_S,
            "the synthetic label and source-label `synthetic`",
        )
        page.wait_for(
            lambda s: (
                s.run_id == run_id
                and s.run_state == "running"
                and list(s.marker_times) == _times(runs.events(run_id))
            ),
            STATE_TIMEOUT_S,
            "the running run with markers equal to its stored events",
        )
        page.click("timeframe-H1")
        page.wait_for(
            lambda s: s.chart_timeframe == "H1" and s.candle_count >= H1_HISTORY_CANDLES,
            SWITCH_TIMEOUT_S,
            f"the H1 chart with {H1_HISTORY_CANDLES} candles",
        )
        page.click("timeframe-M1")
        page.wait_for(lambda s: s.chart_timeframe == "M1", SWITCH_TIMEOUT_S, "back to M1")
        page.traffic.verify()
    runs.ensure_stopped()


@pytest.mark.kind("prod")
def test_AC_I2_05_closed_aggregates_equal_their_m1_candles(api: GatewayApi) -> None:
    """For 3 closed M5 and 3 closed M15 candles from REST, OHLC equal the aggregation of their M1 candles."""
    m1 = _candles(api, "M1", REST_LIMIT)
    for timeframe, size in (("M5", M1_PER_M5), ("M15", M1_PER_M15)):
        closed = [c for c in _candles(api, timeframe, 20) if c["is_closed"]][-3:]
        assert len(closed) == 3, f"fewer than 3 closed {timeframe} candles"
        for candle in closed:
            start = parse_time(candle["open_time"])
            parts = [c for c in m1 if start <= parse_time(c["open_time"]) < start + CANDLE_WINDOW[timeframe]]
            assert len(parts) == size and all(c["is_closed"] for c in parts), (
                f"{timeframe} {candle['open_time']}: {len(parts)} M1 candles"
            )
            expected = aggregate(parts)
            actual = tuple(str(Decimal(candle[f])) for f in ("open", "high", "low", "close"))
            assert actual == tuple(str(Decimal(v)) for v in expected), (
                f"{timeframe} {candle['open_time']}: {actual} != {expected}"
            )


@pytest.mark.kind("prod")
def test_AC_I2_12_grafana_prometheus_and_loki(
    settings: Settings,
    validator: ContractValidator,
    account: ThrowawayAccount,
    secret_files: SecretFiles,
    grafana: GrafanaClient,
) -> None:
    """Grafana login, dashboard, Prometheus targets, Loki lines of every application container."""
    status, location = grafana.anonymous_root_location()
    assert status in (301, 302, 303, 307) and "/login" in location, f"GET / answered {status} {location!r}"
    assert any(DASHBOARD in title for title in grafana.dashboard_titles()), (
        "the provisioned dashboard is missing"
    )
    prometheus = PrometheusClient(settings.prometheus_url, secret_files.read("prometheus_admin_password"))

    def all_up() -> list[str] | None:
        series = prometheus.instant("up")
        values = [str(item["value"][1]) for item in series]
        return values if len(values) >= MIN_TARGETS and all(v == "1" for v in values) else None

    Poller(5.0).until(all_up, PROMETHEUS_WAIT_S, "up == 1 for every scrape target")
    # D-050: the suite itself produces the traffic that must show up in the logs.
    api = GatewayApi(settings.web_url, validator, "rest:web")
    assert api.login(account).status_code == 200
    runs = RunApi(api)
    runs.ensure_stopped()
    with BrowserSession(settings.web_url, validator) as browser:
        page = browser.new_chart_page()
        page.open()
        page.wait_for(
            lambda s: s.candle_count >= 300 and s.connection_status == "connected", 15.0, "the chart"
        )
        page.click("run-start")
        run_id = page.wait_for(lambda s: s.run_state == "running", 15.0, "running").run_id
        Poller(2.0).until(
            lambda: runs.events(run_id) or None, FIRST_EVENT_WAIT_S, "the first event of the run"
        )
        page.click("run-stop")
        page.wait_for(lambda s: s.run_state == "stopped", 15.0, "stopped")
    reply = api.call(
        "GET", "/api/v1/candles", params={"instrument": "EURUSD", "timeframe": "M1", "limit": "5"}
    )
    assert reply.status_code == 200 and reply.correlation_id, reply
    for service in APPLICATION:
        Poller(3.0).until(
            lambda s=service: grafana.log_lines(f'{{service="{s}"}}', LOG_WINDOW_S) or None,  # type: ignore[misc]
            LOG_WAIT_S,
            f"log lines of {service} within the last 5 minutes",
        )

    def services_with_correlation_id() -> set[str] | None:
        found = {
            line.service
            for line in grafana.log_lines(f'{{service=~".+"}} |= "{reply.correlation_id}"', LOG_WINDOW_S)
        }
        return found if {"gateway", "market-data"} <= found else None

    Poller(3.0).until(
        services_with_correlation_id, LOG_WAIT_S, f"gateway and market-data lines for {reply.correlation_id}"
    )


@pytest.mark.kind("prod")
def test_AC_I2_03_login_failed_audit_line_in_loki(
    settings: Settings, validator: ContractValidator, account: ThrowawayAccount, grafana: GrafanaClient
) -> None:
    """A wrong password: 401, no cookie, a `login_failed` audit line of the user in Loki, no password."""
    api = GatewayApi(settings.web_url, validator, "rest:web")
    reply = api.login(account, account.wrong_password)
    assert reply.status_code == 401, f"a wrong password answered {reply.status_code}: {reply.body}"
    assert SESSION_COOKIE not in reply.set_cookie, (
        f"a cookie was set for a wrong password: {reply.set_cookie}"
    )
    audit = AuditLog(grafana)
    Poller(2.0).until(
        lambda: audit.entries("login_failed", account.username, LOG_WINDOW_S) or None,
        LOG_WAIT_S,
        "a login_failed audit line of the user in Loki",
    )
    assert not audit.mentions(account.wrong_password, LOG_WINDOW_S), "the wrong password was logged"
    assert not audit.mentions(account.password, LOG_WINDOW_S), "the password was logged"


@pytest.mark.kind("prod")
def test_AC_I2_08_reload_restores_the_markers_of_a_real_run(
    settings: Settings, validator: ContractValidator, runs: RunApi
) -> None:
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


def _reconnect_cycle(page: ChartPage, trigger: threading.Thread) -> set[str]:
    """Poll the status until it was reconnecting and is connected again; return the statuses seen."""
    seen: set[str] = set()
    deadline = time.monotonic() + RECONNECT_TIMEOUT_S
    while time.monotonic() < deadline:
        status = page.state().connection_status
        seen.add(status)
        if status == "connected" and "reconnecting" in seen and not trigger.is_alive():
            return seen
        time.sleep(0.25)
    raise AssertionError(f"the page did not reconnect; statuses seen: {sorted(seen)}")


@pytest.mark.kind("prod")
def test_AC_I2_10_gateway_restart_with_an_active_run(
    settings: Settings, validator: ContractValidator, api: GatewayApi, runs: RunApi, bridge: HostBridge
) -> None:
    """A restart of the real gateway ends in a reconnect without reload, candles equal REST, markers equal."""
    run = runs.ensure_running(minimum_events=1)
    run_id = str(run["run_id"])
    with BrowserSession(settings.web_url, validator) as browser:
        page = _open(browser, capture_sockets=True)
        page.mark_as_loaded()
        trigger = threading.Thread(target=bridge.request, args=("gateway-restart", BRIDGE_TIMEOUT_S))
        trigger.start()
        try:
            _reconnect_cycle(page, trigger)
        finally:
            trigger.join()
        assert page.is_same_document(), "the page was reloaded after the gateway restart"

        def probe() -> bool | None:
            rest = _candles(api, "M1", HISTORY_CANDLES)
            state = page.state()
            latest = (rest[-1]["open_time"], rest[-1]["close"])
            return True if (state.last_open_time, state.last_close) == latest else None

        Poller(1.0).until(probe, EQUAL_TO_REST_TIMEOUT_S, "the chart to equal the REST candles")
        ReloadedHistory(page, "M1").has_no_duplicates(HISTORY_CANDLES)
        expected = [str(e["event_time"]) for e in runs.events(run_id) if e["type"] == MARKER_EVENT_TYPE]
        page.wait_for(
            lambda s: list(s.marker_times) == expected,
            SWITCH_TIMEOUT_S,
            "marker-times equal to the stored events",
        )
        assert len(set(expected)) == len(expected)
        page.traffic.verify()


@pytest.mark.kind("prod")
def test_AC_I2_11_market_data_stopped_shows_data_unavailable(
    settings: Settings, validator: ContractValidator, bridge: HostBridge
) -> None:
    """With market-data stopped for 4 x T the data-unavailable state appears and clears without a reload."""
    interval_s = settings.candle_interval_s
    with BrowserSession(settings.web_url, validator) as browser:
        page = _open(browser)
        page.mark_as_loaded()
        bridge.request("market-data-stop", BRIDGE_TIMEOUT_S)
        stopped_at = time.monotonic()
        try:
            page.click("timeframe-M5")
            page.wait_for(
                lambda s: s.data_unavailable,
                UNAVAILABLE_AFTER_FAILURE_INTERVALS * interval_s,
                "data-unavailable after a failing request",
            )
            remaining = UNAVAILABLE_AFTER_FAILURE_INTERVALS * interval_s - (time.monotonic() - stopped_at)
            if remaining > 0:
                time.sleep(remaining)
        finally:
            bridge.request("market-data-start", BRIDGE_TIMEOUT_S)
        page.wait_for(
            lambda s: not s.data_unavailable and s.candle_count >= HISTORY_CANDLES,
            CLEARED_AFTER_HEALTHY_S,
            "data-unavailable to clear",
        )
        assert page.is_same_document() and page.traffic.main_frame_navigations == 1, "the page was reloaded"


@pytest.mark.kind("prod")
def test_NC_I2_05_live_markers_while_the_worker_is_down(
    settings: Settings, validator: ContractValidator, runs: RunApi, bridge: HostBridge
) -> None:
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
            bridge.request("worker-stop", BRIDGE_TIMEOUT_S)
            stopped_at = time.monotonic()
            try:
                page.wait_for(
                    lambda s: len(s.marker_times) > markers_before,
                    EVENT_WAIT_S,
                    "a live marker while the worker is down",
                )
                remaining = WORKER_DOWN_INTERVALS * interval_s - (time.monotonic() - stopped_at)
                if remaining > 0:
                    time.sleep(remaining)
            finally:
                bridge.request("worker-start", BRIDGE_TIMEOUT_S)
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


@pytest.mark.kind("prod")
def test_NC_I2_07_broker_down_after_the_start_never_leaves_the_run_starting(
    settings: Settings, validator: ContractValidator, runs: RunApi, bridge: HostBridge
) -> None:
    """rabbitmq down for 5 s after the start: back within 60 s the run runs; it never stays starting."""
    runs.ensure_stopped()
    with BrowserSession(settings.web_url, validator) as browser:
        page = _open(browser)
        previous = page.state().run_id
        clicked = time.monotonic()
        page.click("run-start")
        try:
            bridge.request("rabbitmq-stop", BRIDGE_TIMEOUT_S)
            time.sleep(BROKER_DOWN_S)
        finally:
            bridge.request("rabbitmq-start", BRIDGE_TIMEOUT_S)
        back_after = time.monotonic() - clicked
        settled = page.wait_for(
            lambda s: s.run_id not in ("", previous) and s.run_state not in ("starting", "none", ""),
            START_SETTLE_S,
            "the new run to leave starting",
        )
        run = runs.get(settled.run_id)
        # RabbitMQ needs most of the 60 s to stop and boot again (cpus 0.5) and the clients a few seconds
        # to reconnect: running is required when the broker was back RECONNECT_MARGIN_S before the timeout;
        # at the boundary both outcomes of the document are accepted (failed: start_timeout after 60 s).
        if back_after <= RUN_START_TIMEOUT_S - RECONNECT_MARGIN_S:
            assert settled.run_state == "running", (
                f"the broker was back {back_after:.0f} s after the start, but the run is "
                f"{settled.run_state} {settled.run_reason}"
            )
        else:
            assert settled.run_state in ("running", "failed"), settled.run_state
        if settled.run_state == "failed":
            assert settled.run_reason == "start_timeout", settled.run_reason
            waited = (parse_time(str(run["updated_at"])) - parse_time(str(run["created_at"]))).total_seconds()
            assert waited >= RUN_START_TIMEOUT_S, f"start_timeout after {waited:.1f} s, before 60 s"
        page.traffic.verify()
    bridge.request("stack-wait", BRIDGE_TIMEOUT_S)
    runs.ensure_stopped()


@pytest.mark.kind("prod")
def test_AC_I2_09_make_down_and_up_with_an_active_run(
    settings: Settings,
    validator: ContractValidator,
    runs: RunApi,
    bridge: HostBridge,
    history: HistoryQuery,
    account: ThrowawayAccount,
    observed_stack: Stages,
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
        # The broker's definitions are applied again by rabbitmq-init at every start, which removes the
        # observation queue and its account: drained before the restart, created again after it.
        observed_stack.rabbit_drain()
        bridge.request("stack-restart", BRIDGE_TIMEOUT_S)
        observed_stack.rabbit_create()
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


@pytest.mark.kind("prod")
def test_AC_I2_13_everything_observed_validates(
    host_facts: HostFacts,
    ledger: ValidationLedger,
    observations: ObservationStore,
    bridge: HostBridge,
    observed_stack: Stages,
) -> None:
    """Everything observed validated, RabbitMQ messages of the test queue included; validate.py exits 0."""
    observed_stack.rabbit_drain()
    observed_stack.kafka_sweep()
    observed_stack.rabbit_remove()
    bridge.perform("contracts", BRIDGE_TIMEOUT_S)
    contracts = host_facts.operation("contracts")
    assert contracts.exit_code == 0, f"make contracts exited with {contracts.exit_code}"
    drained = observations.read(RABBIT_DRAINED_FILE)
    assert not drained["invalid"], f"invalid RabbitMQ messages: {drained['invalid'][:3]}"
    summary = ledger.summary()
    assert not summary.invalid, f"{len(summary.invalid)} invalid payloads, first: {summary.invalid[0]}"
    for source in EXPECTED_SOURCES:
        observed = sum(count for name, count in summary.valid_by_source.items() if name.startswith(source))
        assert observed > 0, f"no validated payloads from {source}: {dict(summary.valid_by_source)}"


def _prices(items: list[JsonObject]) -> list[tuple[str, ...]]:
    return [tuple(str(item[field]) for field in PRICE_FIELDS) for item in items]


@pytest.mark.kind("prod")
def test_AC_I1_11_page_shows_the_history_of_other_generator_settings(
    settings: Settings,
    validator: ContractValidator,
    observations: ObservationStore,
    history: HistoryQuery,
    runs: RunApi,
    bridge: HostBridge,
) -> None:
    """Interval 1000 ms, seed 7, 100 history candles, empty database: other history, >= 100 candles shown."""
    runs.ensure_stopped()
    bridge.perform("other-generator", BRIDGE_TIMEOUT_S)
    seed_42: list[JsonObject] = observations.read(SNAPSHOT_FILE)["items"]
    now = (
        CandleApi(settings.web_url, validator, "rest:web")
        .candles(history.first_candles(OTHER_HISTORY_CANDLES))
        .items
    )
    assert len(now) == OTHER_HISTORY_CANDLES, f"{len(now)} history candles"
    identical = sum(
        a == b for a, b in zip(_prices(now), _prices(seed_42[:OTHER_HISTORY_CANDLES]), strict=True)
    )
    assert identical < OTHER_HISTORY_CANDLES, "the history is identical to the one of seed 42"
    with BrowserSession(settings.web_url, validator) as browser:
        page = browser.new_chart_page()
        page.open()
        page.wait_until(lambda s: s.candle_count >= OTHER_HISTORY_CANDLES, PAGE_LOAD_BUDGET_S, "100 candles")
        page.traffic.verify()
