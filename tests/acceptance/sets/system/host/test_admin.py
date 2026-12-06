"""Administrator access through the published loopback ports (AC-I2-19), on the host network.

Moved from the iteration 3 suite (checks/test_i2_infra.py, run by run-regression.sh on the host network). The
runner runs this directory in the service `acceptance-host` while the whole stack runs.
"""

from __future__ import annotations

import os

import httpx
import pytest
from confluent_kafka import KafkaException
from confluent_kafka.admin import AdminClient

from acceptance.account import SecretFiles
from acceptance.bridge import HostBridge
from acceptance.config import Settings
from acceptance.hostfacts import HostFacts
from acceptance.kafka import KafkaCredentials
from acceptance.observability import GrafanaClient, PrometheusClient
from acceptance.polling import Poller
from acceptance.rabbit import RabbitManagement

BRIDGE_TIMEOUT_S = 600.0
KAFKA_UI_START_S = 300.0
ADMIN_PASSWORDS = (
    "grafana_admin_password",
    "rabbitmq_admin_password",
    "prometheus_admin_password",
    "postgres_admin_password",
    "redis_admin_password",
    "kafka_admin_password",
    "kafka_ui_admin_password",
)


class KafkaAdminProbe:
    """Lists the topics through the administrator listener with the given credentials."""

    def __init__(self, bootstrap: str, username: str | None, password: str | None) -> None:
        """Prepare an admin client; without a user name no credentials are sent."""
        config: dict[str, str | int | float | bool] = {
            "bootstrap.servers": bootstrap,
            "socket.timeout.ms": 8000,
        }
        if username is not None and password is not None:
            config.update(KafkaCredentials(username, password).client_config())
        self._client = AdminClient(config)

    def lists_topics(self) -> bool:
        """Whether the listener answered with the topics."""
        try:
            return "strategy.events.v1" in self._client.list_topics(timeout=12).topics
        except KafkaException:
            return False


class KafkaUiProbe:
    """The Kafka UI of the admin-tools profile on its loopback port."""

    def __init__(self, base_url: str) -> None:
        """Use base_url."""
        self._base = base_url

    def answers(self) -> bool:
        """Whether the UI answers at all within its start time."""

        def probe() -> bool | None:
            try:
                httpx.get(self._base, timeout=5, follow_redirects=False)
            except httpx.HTTPError:
                return None
            return True

        return bool(Poller(2.0).until(probe, KAFKA_UI_START_S, f"Kafka UI on {self._base}"))

    def assert_login(self, password: str, wrong: str) -> None:
        """Anonymous is sent to the login; admin logs in and lists the topics; a wrong password is refused."""
        anonymous = httpx.get(f"{self._base}/api/clusters", follow_redirects=False, timeout=10)
        assert anonymous.status_code in (301, 302, 303, 307, 401) and "login" in (
            anonymous.headers.get("location", "login")
        ), anonymous
        ok = httpx.post(
            f"{self._base}/login",
            data={"username": "admin", "password": password},
            follow_redirects=False,
            timeout=10,
        )
        assert ok.status_code in (302, 303) and "login" not in ok.headers.get("location", "login"), ok.headers
        bad = httpx.post(
            f"{self._base}/login",
            data={"username": "admin", "password": wrong},
            follow_redirects=False,
            timeout=10,
        )
        assert "error" in bad.headers.get("location", ""), "Kafka UI accepted a wrong password"
        with httpx.Client(base_url=self._base, timeout=15, follow_redirects=False) as client:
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


@pytest.mark.kind("prod")
def test_AC_I2_19_administrator_access_with_and_without_the_password(
    host_facts: HostFacts, settings: Settings, secret_files: SecretFiles, bridge: HostBridge
) -> None:
    """Every administrator endpoint opens for admin and refuses a missing or wrong password."""
    bridge.perform("admin-tools-up", BRIDGE_TIMEOUT_S)
    try:
        bridge.perform("admin-clients", BRIDGE_TIMEOUT_S)
        bridge.perform("admin-info", BRIDGE_TIMEOUT_S)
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
            password = secret_files.read(f"rabbitmq_{account.replace('-', '_')}_password")
            assert RabbitManagement(rabbit_url, account, password).status() != 200, (
                f"{account} can use the management interface"
            )
        prometheus = PrometheusClient(settings.prometheus_url, secret_files.read("prometheus_admin_password"))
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
        assert KafkaAdminProbe(settings.kafka_bootstrap, "admin", kafka_pw).lists_topics(), (
            "admin cannot list topics through 9094"
        )
        assert not KafkaAdminProbe(settings.kafka_bootstrap, "admin", wrong).lists_topics(), (
            "Kafka accepted a wrong password"
        )
        assert not KafkaAdminProbe(settings.kafka_bootstrap, None, None).lists_topics(), (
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
        ui = KafkaUiProbe(f"http://127.0.0.1:{os.environ['KAFKA_UI_PORT']}")
        assert ui.answers()
        ui.assert_login(secret_files.read("kafka_ui_admin_password"), wrong)
        info = host_facts.text("admin-info.log")
        for name in ADMIN_PASSWORDS:
            assert secret_files.read(name) not in info, f"make admin-info printed {name}"
    finally:
        bridge.perform("admin-tools-down", BRIDGE_TIMEOUT_S)
