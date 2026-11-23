"""Judgements of the stack facts and infrastructure checks: AC-I2-01, 12, 13, 14, 15, 19."""

from __future__ import annotations

import os
import re
import time

import httpx
from confluent_kafka import KafkaException
from confluent_kafka.admin import AdminClient

from acceptance.account import SecretFiles, ThrowawayAccount
from acceptance.browser import BrowserSession
from acceptance.config import Settings
from acceptance.contracts import ContractValidator, ValidationLedger
from acceptance.hostfacts import HostFacts
from acceptance.kafka import KafkaCredentials, KafkaPublisher
from acceptance.observability import GrafanaClient, PrometheusClient
from acceptance.observations import ObservationStore
from acceptance.polling import Poller
from acceptance.portplan import PortPlan
from acceptance.rabbit import STATUS_QUEUE, AmqpClient, RabbitManagement
from acceptance.rest import GatewayApi
from acceptance.runs import RunApi, parse_time
from acceptance.stackfacts import MeasureTable, ProcessList, StackInspection, StartupTimeline
from acceptance.stages import RABBIT_DRAINED_FILE

UP_TIMEOUT_S = 300
LONG_RUNNING = (
    "postgres",
    "redis",
    "rabbitmq",
    "kafka",
    "market-data",
    "strategy-execution",
    "strategy-management",
    "strategy-management-worker",
    "strategy-outcomes",
    "strategy-outcomes-worker",
    "gateway",
    "web",
    "prometheus",
    "loki",
    "alloy",
    "grafana",
)
ONE_SHOT = ("kafka-init", "rabbitmq-init")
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
START_AFTER = {
    "alloy": ("loki",),
    "kafka-init": ("kafka",),
    "rabbitmq-init": ("rabbitmq",),
    "market-data": ("postgres", "kafka-init"),
    "strategy-outcomes": ("postgres", "kafka-init"),
    "strategy-outcomes-worker": ("postgres", "kafka-init"),
    "strategy-management": ("postgres", "rabbitmq-init", "kafka-init"),
    "strategy-management-worker": ("postgres", "rabbitmq-init", "kafka-init"),
    "strategy-execution": ("kafka-init", "rabbitmq-init", "market-data"),
    "gateway": ("redis", "kafka-init", "market-data"),
    "web": ("gateway",),
    "grafana": ("prometheus", "loki"),
}
LOOPBACK = "127.0.0.1"
# docs/design.md, table "Containers": published ports of the default stack.
PUBLISHED = {
    service: PortPlan.from_environment().ports_of(service)
    for service in PortPlan.from_environment().by_service
}
# docs/design.md, table "Containers": (memory limit in MiB, CPU limit).
LIMITS = {
    "kafka": (640, 1.0),
    "kafka-init": (256, 0.5),
    "postgres": (384, 0.5),
    "rabbitmq": (320, 0.5),
    "rabbitmq-init": (64, 0.25),
    "redis": (64, 0.25),
    "market-data": (128, 0.5),
    "strategy-execution": (384, 1.0),
    "strategy-management": (160, 0.5),
    "strategy-management-worker": (96, 0.25),
    "strategy-outcomes": (160, 0.5),
    "strategy-outcomes-worker": (96, 0.25),
    "gateway": (192, 0.5),
    "web": (48, 0.25),
    "prometheus": (192, 0.5),
    "loki": (192, 0.5),
    "alloy": (128, 0.25),
    "grafana": (192, 0.5),
}
MEASURE_RUN_AGE_S = 600
KAFKA_UI_START_S = 300
LOG_WINDOW_S = 300.0
LOG_WAIT_S = 90.0
FIRST_EVENT_WAIT_S = 150.0
PROMETHEUS_WAIT_S = 90.0
MIN_TARGETS = 8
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
DASHBOARD = "Trader Assistant"
DB_DENIED = re.compile(r"permission denied|no pg_hba|FATAL", re.IGNORECASE)


def test_AC_I2_01(host_facts: HostFacts) -> None:
    """Clean start within 300 s: 16 containers healthy, both init containers exited 0, start order kept."""
    assert host_facts.operation("clean").exit_code == 0, "make clean failed"
    up = host_facts.operation("up")
    assert up.exit_code == 0, f"make up exited with {up.exit_code}"
    assert up.seconds <= UP_TIMEOUT_S, f"make up took {up.seconds:.0f} s"
    states = {entry["Service"]: entry for entry in host_facts.json_lines("up-ps.json")}
    for service in LONG_RUNNING:
        assert service in states, f"{service} is missing: {sorted(states)}"
        assert states[service]["State"] == "running" and states[service]["Health"] == "healthy", states[
            service
        ]
    for service in ONE_SHOT:
        assert states[service]["State"] == "exited" and states[service]["ExitCode"] == 0, states[service]
    timeline = StartupTimeline(host_facts.json_lines("up-events.jsonl"))
    for service, dependencies in START_AFTER.items():
        started = timeline.first_start(service)
        assert started is not None, f"no start event of {service}"
        for dependency in dependencies:
            ready = timeline.ready_time(dependency)
            assert ready is not None, f"{dependency} never became ready"
            assert started >= ready, (
                f"{service} started {(ready - started) / 1e6:.0f} ms before {dependency} was ready"
            )


def test_AC_I2_12(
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


def test_AC_I2_13(host_facts: HostFacts, ledger: ValidationLedger, observations: ObservationStore) -> None:
    """Everything observed validated; validate.py exits 0 with the iteration 1 examples."""
    contracts = host_facts.operation("contracts")
    assert contracts.exit_code == 0, f"make contracts exited with {contracts.exit_code}"
    drained = observations.read(RABBIT_DRAINED_FILE)
    assert not drained["invalid"], f"invalid RabbitMQ messages: {drained['invalid'][:3]}"
    summary = ledger.summary()
    assert not summary.invalid, f"{len(summary.invalid)} invalid payloads, first: {summary.invalid[0]}"
    for source in EXPECTED_SOURCES:
        observed = sum(count for name, count in summary.valid_by_source.items() if name.startswith(source))
        assert observed > 0, f"no validated payloads from {source}: {dict(summary.valid_by_source)}"


def test_AC_I2_14(host_facts: HostFacts, settings: Settings, secret_files: SecretFiles) -> None:
    """Ports, UIDs, secrets, Docker socket, per-account isolation and the dependency audit."""
    inspection = StackInspection(host_facts.json("inspect.json"))
    for service, container in inspection.containers.items():
        published = container.published_ports
        expected = PUBLISHED.get(service, set())
        assert {port for _, port in published} == expected, (
            f"{service} publishes {published}, expected ports {expected}"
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
    assert host_facts.operation("audit").exit_code == 0, "make audit failed; see audit.log"


def test_AC_I2_15(host_facts: HostFacts, runs: RunApi) -> None:
    """After 10 minutes with an active run every container has its limits and stays within its memory."""
    assert host_facts.operation("measure").exit_code == 0, "make measure failed"
    measured_at = host_facts.operation("measure").started_epoch_ms / 1000
    run = runs.latest()
    assert run is not None and run["state"] == "running", f"no active run: {run}"
    assert measured_at - parse_time(str(run["created_at"])).timestamp() >= MEASURE_RUN_AGE_S, (
        "the run was younger than 10 minutes when the measurement started"
    )
    inspection = StackInspection(host_facts.json("inspect-measure.json"))
    table = MeasureTable(host_facts.text("measure.md"))
    for service, (memory_mib, cpus) in LIMITS.items():
        container = inspection.containers[service]
        assert container.memory_limit_mib == memory_mib, (
            f"{service}: memory limit {container.memory_limit_mib} MiB"
        )
        assert container.cpu_limit == cpus, f"{service}: cpu limit {container.cpu_limit}"
        row = table.row_for(service)
        assert row is not None, f"{service} is missing in the measure table"
        assert (row.memory_limit_mib, row.cpu_limit) == (memory_mib, cpus), row
        if row.memory_max_mib is not None:
            assert row.memory_max_mib <= memory_mib, (
                f"{service} used {row.memory_max_mib} MiB of {memory_mib} MiB"
            )
        assert not container.document["State"]["OOMKilled"], f"{service} was killed for memory"


def _kafka_admin(bootstrap: str, username: str | None, password: str | None) -> AdminClient:
    config: dict[str, str | int | float | bool] = {"bootstrap.servers": bootstrap, "socket.timeout.ms": 8000}
    if username is not None and password is not None:
        config.update(KafkaCredentials(username, password).client_config())
    return AdminClient(config)


def _lists_topics(client: AdminClient) -> bool:
    try:
        return "strategy.events.v1" in client.list_topics(timeout=12).topics
    except KafkaException:
        return False


def test_AC_I2_19(host_facts: HostFacts, settings: Settings, secret_files: SecretFiles) -> None:
    """Every administrator endpoint opens for admin and refuses a missing or wrong password."""
    wrong = "wrong-password-" + secret_files.read("grafana_admin_password")[:4]
    grafana_pw = secret_files.read("grafana_admin_password")
    grafana = GrafanaClient(settings.grafana_url, grafana_pw)
    assert grafana.status_with("/api/org", ("admin", grafana_pw)) == 200
    assert grafana.status_with("/api/org", None) == 401
    assert grafana.status_with("/api/org", ("admin", wrong)) == 401
    rabbit_pw = secret_files.read("rabbitmq_admin_password")
    rabbit_url = settings.rabbitmq_management_url
    admin = RabbitManagement(rabbit_url, "admin", rabbit_pw)
    assert admin.queue_names(), "admin sees no queues"
    assert httpx.get(f"{rabbit_url}/api/overview", timeout=10).status_code == 401
    assert RabbitManagement(rabbit_url, "admin", wrong).status() == 401
    for account in ("strategy-management", "strategy-execution"):
        pw = secret_files.read(f"rabbitmq_{account.replace('-', '_')}_password")
        assert RabbitManagement(rabbit_url, account, pw).status() != 200, (
            f"{account} can use the management interface"
        )
    prometheus_pw = secret_files.read("prometheus_admin_password")
    prometheus = PrometheusClient(settings.prometheus_url, prometheus_pw)
    assert prometheus.instant("up"), "Prometheus lists no targets for admin"
    assert prometheus.status_without_credentials() == 401
    assert (
        httpx.get(
            f"{settings.prometheus_url}/api/v1/query",
            params={"query": "up"},
            auth=("admin", wrong),
            timeout=10,
        ).status_code
        == 401
    )
    kafka_pw = secret_files.read("kafka_admin_password")
    assert _lists_topics(_kafka_admin(settings.kafka_bootstrap, "admin", kafka_pw)), (
        "admin cannot list topics through 9094"
    )
    assert not _lists_topics(_kafka_admin(settings.kafka_bootstrap, "admin", wrong)), (
        "Kafka accepted a wrong password"
    )
    assert not _lists_topics(_kafka_admin(settings.kafka_bootstrap, None, None)), (
        "Kafka accepted no credentials"
    )
    postgres = host_facts.text("admin-postgres.txt")
    assert "market_data" in postgres and "strategy_outcomes" in postgres, (
        f"admin cannot list the databases:\n{postgres}"
    )
    assert "refused-without-password" in postgres and "refused-with-wrong-password" in postgres, postgres
    redis = host_facts.text("admin-redis.txt")
    assert "PONG" in redis and "scan-ok" in redis, f"admin cannot use Redis:\n{redis}"
    assert "refused-without-password" in redis and "refused-with-wrong-password" in redis, redis
    _check_kafka_ui(settings, secret_files, wrong)
    info = host_facts.text("admin-info.log")
    for name in (
        "grafana_admin_password",
        "rabbitmq_admin_password",
        "prometheus_admin_password",
        "postgres_admin_password",
        "redis_admin_password",
        "kafka_admin_password",
        "kafka_ui_admin_password",
    ):
        assert secret_files.read(name) not in info, f"make admin-info printed {name}"


def _check_kafka_ui(settings: Settings, secret_files: SecretFiles, wrong: str) -> None:
    base = f"http://127.0.0.1:{os.environ.get('KAFKA_UI_PORT', '8081')}"
    assert host_facts_available(base), f"Kafka UI does not answer on {base}"
    anonymous = httpx.get(f"{base}/api/clusters", follow_redirects=False, timeout=10)
    assert anonymous.status_code in (301, 302, 303, 307, 401) and "login" in (
        anonymous.headers.get("location", "login")
    ), anonymous
    password = secret_files.read("kafka_ui_admin_password")
    ok = httpx.post(
        f"{base}/login", data={"username": "admin", "password": password}, follow_redirects=False, timeout=10
    )
    assert ok.status_code in (302, 303) and "login" not in ok.headers.get("location", "login"), ok.headers
    bad = httpx.post(
        f"{base}/login", data={"username": "admin", "password": wrong}, follow_redirects=False, timeout=10
    )
    assert "error" in bad.headers.get("location", ""), "Kafka UI accepted a wrong password"
    with httpx.Client(base_url=base, timeout=15, follow_redirects=False) as client:
        client.post("/login", data={"username": "admin", "password": password})
        clusters = client.get("/api/clusters")
        assert clusters.status_code == 200 and clusters.json(), clusters.text[:200]
        name = clusters.json()[0]["name"]
        topics = Poller(3.0).until(
            lambda: r if (r := client.get(f"/api/clusters/{name}/topics")).status_code == 200 else None,
            KAFKA_UI_START_S,
            "Kafka UI to list the topics",
        )
        assert "strategy.events.v1" in topics.text, topics.text[:200]


def host_facts_available(url: str) -> bool:
    """Whether the URL answers at all within a few seconds."""
    deadline = time.monotonic() + KAFKA_UI_START_S
    while time.monotonic() < deadline:
        try:
            httpx.get(url, timeout=5, follow_redirects=False)
            return True
        except httpx.HTTPError:
            time.sleep(2)
    return False
