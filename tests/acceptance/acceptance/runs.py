"""Runs of the strategy through the public REST API, and the questions the checks ask about them."""

from __future__ import annotations

from datetime import datetime, timedelta

from acceptance.jsontypes import JsonObject
from acceptance.polling import Poller
from acceptance.rest import ApiResponse, GatewayApi

INSTRUMENT = "EURUSD"
ACTIVE_STATES = ("starting", "running", "stopping")
RUNNING_TIMEOUT_S = 90.0
EVENT_PAGE_LIMIT = 1000
M5 = timedelta(minutes=5)
EVENT_EVERY_N_CANDLES = 5
SECONDS_PER_EVENT = 60.0
EVENT_SLACK_S = 60.0


def parse_time(text: str) -> datetime:
    """An RFC 3339 timestamp with Z."""
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def format_time(moment: datetime) -> str:
    """The timestamp form of the contracts."""
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


class RunApi:
    """start, stop, latest and stored events of runs."""

    def __init__(self, api: GatewayApi) -> None:
        """Use api (with a session)."""
        self._api = api

    def latest(self) -> JsonObject | None:
        """The latest run or None."""
        run: JsonObject | None = self._api.call("GET", "/api/v1/runs/latest").body["run"]
        return run

    def start(self, instrument: str = INSTRUMENT) -> ApiResponse:
        """POST /api/v1/runs."""
        return self._api.call("POST", "/api/v1/runs", json_body={"instrument": instrument})

    def stop(self, run_id: str) -> ApiResponse:
        """POST /api/v1/runs/{id}/stop."""
        return self._api.call("POST", f"/api/v1/runs/{run_id}/stop")

    def get(self, run_id: str) -> JsonObject:
        """GET /api/v1/runs/{id}."""
        return self._api.call("GET", f"/api/v1/runs/{run_id}").body

    def events(self, run_id: str) -> list[JsonObject]:
        """All stored events of a run, following next_after_sequence."""
        collected: list[JsonObject] = []
        after = 0
        while True:
            page = self._api.call(
                "GET",
                f"/api/v1/runs/{run_id}/events",
                params={"after_sequence": str(after), "limit": str(EVENT_PAGE_LIMIT)},
            ).body
            collected.extend(page["items"])
            if page["next_after_sequence"] is None:
                return collected
            after = int(page["next_after_sequence"])

    def active_run(self) -> JsonObject | None:
        """The latest run when it is active."""
        run = self.latest()
        return run if run is not None and run["state"] in ACTIVE_STATES else None

    def ensure_stopped(self) -> None:
        """Stop an active run and wait until it is terminal."""
        run = self.active_run()
        if run is None:
            return
        self.stop(str(run["run_id"]))
        Poller(0.5).until(
            lambda: True if (r := self.latest()) is not None and r["state"] not in ACTIVE_STATES else None,
            RUNNING_TIMEOUT_S,
            "the run to stop",
        )

    def ensure_running(self, minimum_events: int = 0) -> JsonObject:
        """Start a run unless one is active; wait for `running` and for the minimum number of events."""
        poller = Poller(0.5)
        if self.active_run() is None:
            started = self.start()
            assert started.status_code == 202, f"start answered {started.status_code}: {started.body}"
        run = poller.until(
            lambda: r if (r := self.latest()) is not None and r["state"] == "running" else None,
            RUNNING_TIMEOUT_S,
            "the run to be running",
        )
        poller.until(
            lambda: True if len(self.events(str(run["run_id"]))) >= minimum_events else None,
            SECONDS_PER_EVENT * minimum_events + EVENT_SLACK_S,
            f"{minimum_events} stored events",
        )
        return run


def aggregate(candles: list[JsonObject]) -> tuple[str, str, str, str]:
    """open, high, low, close of M1 candles in time order, as decimal strings (compared numerically)."""
    from decimal import Decimal

    opens = [Decimal(c["open"]) for c in candles]
    highs = [Decimal(c["high"]) for c in candles]
    lows = [Decimal(c["low"]) for c in candles]
    closes = [Decimal(c["close"]) for c in candles]
    return str(opens[0]), str(max(highs)), str(min(lows)), str(closes[-1])
