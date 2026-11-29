"""The checks' side of the stubs: recorded requests, violations, scenario control, a local stub process."""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType

import httpx

from acceptance.jsontypes import JsonObject
from acceptance.polling import Poller

REQUEST_TIMEOUT_S = 10.0
START_TIMEOUT_S = 30.0
STOP_TIMEOUT_S = 10.0
POLL_INTERVAL_S = 0.2


@dataclass(frozen=True)
class StubViolation:
    """A request a stub received that broke the contract."""

    role: str
    method: str
    path: str
    status: int
    violations: tuple[str, ...]

    def describe(self) -> str:
        """One line for a failure message."""
        return f"{self.role}: {self.method} {self.path} answered {self.status}: {'; '.join(self.violations)}"


class StubClient:
    """Reads the record of one stub and changes its scenario (control endpoints under /_stub/)."""

    def __init__(self, role: str, base_url: str) -> None:
        """Talk to the stub of role at base_url."""
        self._role = role
        self._base_url = base_url.rstrip("/")

    @property
    def role(self) -> str:
        """The replaced service."""
        return self._role

    def requests(self, since: int = 0) -> list[JsonObject]:
        """Every recorded request after position since."""
        reply = httpx.get(
            f"{self._base_url}/_stub/requests", params={"since": str(since)}, timeout=REQUEST_TIMEOUT_S
        )
        reply.raise_for_status()
        records: list[JsonObject] = reply.json()["requests"]
        return records

    def request_count(self) -> int:
        """How many requests the stub has recorded so far."""
        return len(self.requests())

    def violations(self, since: int = 0) -> list[StubViolation]:
        """The recorded requests after position since that broke the contract."""
        reply = httpx.get(
            f"{self._base_url}/_stub/violations", params={"since": str(since)}, timeout=REQUEST_TIMEOUT_S
        )
        reply.raise_for_status()
        return [
            StubViolation(
                self._role, str(e["method"]), str(e["path"]), int(e["status"]), tuple(e["violations"])
            )
            for e in reply.json()["violations"]
        ]

    def control(self, action: str, target: str, body: JsonObject) -> JsonObject:
        """POST /_stub/<action>/<target>."""
        reply = httpx.post(f"{self._base_url}/_stub/{action}/{target}", json=body, timeout=REQUEST_TIMEOUT_S)
        reply.raise_for_status()
        answer: JsonObject = reply.json()
        return answer

    def close_sockets(self, code: int) -> JsonObject:
        """POST /_stub/ws-close: the stub closes its open WebSocket connections with code."""
        reply = httpx.post(f"{self._base_url}/_stub/ws-close", json={"code": code}, timeout=REQUEST_TIMEOUT_S)
        reply.raise_for_status()
        answer: JsonObject = reply.json()
        return answer


class LocalStub:
    """A stub process inside the acceptance container (for sets without a stub container), on 127.0.0.1."""

    def __init__(self, role: str, port: int, code_dir: Path, environment: dict[str, str]) -> None:
        """Run `python -m stubs --role role --port port` from code_dir with environment added."""
        self._role = role
        self._port = port
        self._code_dir = code_dir
        self._environment = {**os.environ, **environment}
        self._process: subprocess.Popen[bytes] | None = None

    @property
    def url(self) -> str:
        """Base URL of the stub."""
        return f"http://127.0.0.1:{self._port}"

    def __enter__(self) -> StubClient:
        """Start the process and wait until it is ready."""
        self._process = subprocess.Popen(
            [sys.executable, "-m", "stubs", "--role", self._role, "--port", str(self._port)],
            cwd=self._code_dir,
            env=self._environment,
        )
        Poller(POLL_INTERVAL_S).until_true(self._ready, START_TIMEOUT_S, f"the local {self._role} stub")
        return StubClient(self._role, self.url)

    def __exit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None
    ) -> None:
        """Stop the process."""
        if self._process is not None:
            self._process.terminate()
            self._process.wait(STOP_TIMEOUT_S)

    def _ready(self) -> bool:
        if self._process is not None and self._process.poll() is not None:
            raise AssertionError(f"the local {self._role} stub exited with {self._process.returncode}")
        try:
            return (
                httpx.get(f"{self.url}/health/ready", timeout=REQUEST_TIMEOUT_S).status_code == httpx.codes.OK
            )
        except httpx.TransportError:
            return False


@dataclass(frozen=True)
class ViolatingRequest:
    """A request that breaks the contract of a role in one known way."""

    method: str
    path: str
    params: dict[str, str]
    json_body: JsonObject | None
    broken_rule: str

    def send(self, base_url: str) -> httpx.Response:
        """Send it to a stub at base_url."""
        return httpx.request(
            self.method,
            f"{base_url}{self.path}",
            params=self.params,
            json=self.json_body,
            timeout=REQUEST_TIMEOUT_S,
        )


class ViolatingRequests:
    """One violating request per role, modelled on the negative checks of the earlier iterations."""

    BY_ROLE = {
        "market-data": ViolatingRequest(
            "GET", "/api/v1/candles", {"instrument": "EURUSD", "timeframe": "M2"}, None, "timeframe"
        ),
        "strategy-management": ViolatingRequest(
            "POST", "/api/v1/runs", {}, {"instrument": "EURUSD", "timeframe": "M5"}, "Additional properties"
        ),
        "strategy-outcomes": ViolatingRequest("GET", "/api/v1/runs/not-a-uuid/events", {}, None, "run_id"),
        "gateway": ViolatingRequest(
            "GET", "/api/v1/candles", {"instrument": "eurusd", "timeframe": "M1"}, None, "instrument"
        ),
    }

    @classmethod
    def of(cls, role: str) -> ViolatingRequest:
        """The violating request of role."""
        return cls.BY_ROLE[role]
