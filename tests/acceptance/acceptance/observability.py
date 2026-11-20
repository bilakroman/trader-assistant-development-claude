"""Grafana (and Loki through its datasource proxy) and Prometheus, as an administrator reaches them."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass

import httpx

from acceptance.jsontypes import JsonDocument, JsonObject

HTTP_TIMEOUT_S = 15.0
NS_PER_S = 1_000_000_000
LOKI_LIMIT = 1000


@dataclass(frozen=True)
class LogLine:
    """A Loki line with its labels."""

    service: str
    text: str

    def as_json(self) -> JsonObject | None:
        """The line decoded as a JSON object, or None."""
        start = self.text.find("{")
        if start < 0:
            return None
        try:
            decoded = json.loads(self.text[start:])
        except ValueError:
            return None
        return decoded if isinstance(decoded, dict) else None


class GrafanaClient:
    """Grafana API with the administrator account."""

    def __init__(self, base_url: str, admin_password: str) -> None:
        """Talk to base_url as `admin`."""
        self._base_url = base_url
        self._auth = ("admin", admin_password)

    def anonymous_root_location(self) -> tuple[int, str]:
        """Status and Location of GET / without credentials (no redirect followed)."""
        response = httpx.get(f"{self._base_url}/", follow_redirects=False, timeout=HTTP_TIMEOUT_S)
        return response.status_code, response.headers.get("location", "")

    def status_with(self, path: str, auth: tuple[str, str] | None) -> int:
        """Status of a GET with the given basic-auth pair or none."""
        return httpx.get(f"{self._base_url}{path}", auth=auth, timeout=HTTP_TIMEOUT_S).status_code

    def dashboard_titles(self) -> list[str]:
        """Titles of the dashboards the administrator sees."""
        response = httpx.get(
            f"{self._base_url}/api/search",
            params={"type": "dash-db"},
            auth=self._auth,
            timeout=HTTP_TIMEOUT_S,
        )
        response.raise_for_status()
        return [str(item["title"]) for item in response.json()]

    def _loki_uid(self) -> str:
        response = httpx.get(f"{self._base_url}/api/datasources", auth=self._auth, timeout=HTTP_TIMEOUT_S)
        response.raise_for_status()
        for source in response.json():
            if source["type"] == "loki":
                return str(source["uid"])
        raise AssertionError("Grafana has no Loki datasource")

    def log_lines(self, query: str, since_s: float) -> list[LogLine]:
        """Lines of a LogQL query within the last since_s seconds."""
        now = time.time()
        response = httpx.get(
            f"{self._base_url}/api/datasources/proxy/uid/{self._loki_uid()}/loki/api/v1/query_range",
            params={
                "query": query,
                "start": str(int((now - since_s) * NS_PER_S)),
                "end": str(int((now + 5) * NS_PER_S)),
                "limit": str(LOKI_LIMIT),
                "direction": "backward",
            },
            auth=self._auth,
            timeout=HTTP_TIMEOUT_S,
        )
        response.raise_for_status()
        lines: list[LogLine] = []
        for stream in response.json()["data"]["result"]:
            service = str(stream["stream"].get("service", ""))
            lines.extend(LogLine(service, str(entry[1])) for entry in stream["values"])
        return lines


class PrometheusClient:
    """Prometheus HTTP API with basic auth."""

    def __init__(self, base_url: str, admin_password: str) -> None:
        """Talk to base_url as `admin`."""
        self._base_url = base_url
        self._auth = ("admin", admin_password)

    def status_without_credentials(self) -> int:
        """Status of the ready probe without credentials."""
        return httpx.get(
            f"{self._base_url}/api/v1/query", params={"query": "up"}, timeout=HTTP_TIMEOUT_S
        ).status_code

    def instant(self, query: str) -> list[JsonDocument]:
        """Result vector of an instant query."""
        response = httpx.get(
            f"{self._base_url}/api/v1/query", params={"query": query}, auth=self._auth, timeout=HTTP_TIMEOUT_S
        )
        response.raise_for_status()
        result: list[JsonDocument] = response.json()["data"]["result"]
        return result


class AuditLog:
    """Audit lines of the gateway in Loki (AGENTS.md, Logging)."""

    def __init__(self, grafana: GrafanaClient) -> None:
        """Search through grafana."""
        self._grafana = grafana

    def entries(self, action: str, username: str, since_s: float) -> list[JsonObject]:
        """Audit entries of the gateway with this action and user name within the last since_s seconds."""
        found: list[JsonObject] = []
        for line in self._grafana.log_lines(f'{{service="gateway"}} |= "{action}"', since_s):
            entry = line.as_json()
            if (
                entry
                and entry.get("audit") is True
                and entry.get("action") == action
                and entry.get("username") == username
            ):
                found.append(entry)
        return found

    def mentions(self, text: str, since_s: float) -> bool:
        """Whether any gateway line within the window contains the text."""
        return bool(self._grafana.log_lines(f'{{service="gateway"}} |= "{text}"', since_s))
