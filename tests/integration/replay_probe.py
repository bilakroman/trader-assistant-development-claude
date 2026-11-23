"""Replay-mode probe of the integration flow (T-I3-06): login, source, candles of every timeframe, one run to the end.

Usage (inside the backend network of a replay stack, see `make integration-replay`):
    python -I replay_probe.py STRATEGY_ID
Environment: GATEWAY_URL, SECRETS_DIR (the test account password file `test-account-password`), FIXTURE_FILE (the CSV file
that was imported), ACCOUNT_NAME (default `test`), INSTRUMENT (default EURUSD), TIMEOUT_S (default 180).
The strategy itself is chosen by DEFAULT_STRATEGY_ID of the stack; STRATEGY_ID names what the run is expected to emit.
Prints one JSON line with the result and exits non-zero when a check fails.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

POLL_INTERVAL_S = 0.5
SESSION_COOKIE = "ta_session"
TIMEFRAMES = ("M1", "M5", "M15", "H1")
CANDLE_LIMIT = 1000
EVENT_PAGE_LIMIT = 500
ACTIVE_RUN_STATES = ("starting", "running", "stopping")
EXPECTED_EVENT_TYPES = {
    "every-fifth-candle": {"MARKER"},
    "demo-buy": {"BUY"},
    "demo-sell": {"SELL"},
    "demo-message": {"MESSAGE"},
    "demo-h1-direction": {"BUY", "SELL"},
}


class ProbeFailure(AssertionError):
    """A check of the probe failed."""


class Gateway:
    """The REST API of the gateway with one session."""

    def __init__(self, base_url: str) -> None:
        self._base_url = base_url
        self._cookie = ""

    def login(self, username: str, password: str) -> None:
        request = urllib.request.Request(
            f"{self._base_url}/api/v1/session",
            data=json.dumps({"username": username, "password": password}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            set_cookie = response.headers.get("Set-Cookie", "")
        name, _, value = set_cookie.split(";", 1)[0].partition("=")
        if name.strip() != SESSION_COOKIE:
            raise ProbeFailure(f"login gave no {SESSION_COOKIE} cookie")
        self._cookie = f"{SESSION_COOKIE}={value}"

    def call(self, method: str, path: str, body: dict[str, str] | None = None) -> dict[str, object]:
        request = urllib.request.Request(
            f"{self._base_url}{path}",
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Cookie": self._cookie},
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                payload = response.read()
        except urllib.error.HTTPError as error:
            raise ProbeFailure(f"{method} {path} answered {error.code}: {error.read()[:300]!r}") from error
        parsed: dict[str, object] = json.loads(payload) if payload else {}
        return parsed


class ReplayProbe:
    """Runs the checks against a replay stack and reports what it saw."""

    def __init__(self, gateway: Gateway, instrument: str, expected_rows: int, timeout_s: float) -> None:
        self._gateway = gateway
        self._instrument = instrument
        self._expected_rows = expected_rows
        self._deadline = time.monotonic() + timeout_s

    def wait_for(self, description: str, check):  # type: ignore[no-untyped-def]
        while time.monotonic() < self._deadline:
            try:
                result = check()
            except (ProbeFailure, OSError):
                result = None  # the service is restarting
            if result:
                return result
            time.sleep(POLL_INTERVAL_S)
        raise ProbeFailure(f"timed out waiting for {description}")

    def source(self) -> dict[str, object]:
        return self._gateway.call("GET", "/api/v1/source")

    def candles(self, timeframe: str) -> list[dict[str, object]]:
        path = f"/api/v1/candles?instrument={self._instrument}&timeframe={timeframe}&limit={CANDLE_LIMIT}"
        items = self._gateway.call("GET", path)["items"]
        assert isinstance(items, list)
        return items

    def events(self, run_id: str) -> list[dict[str, object]]:
        collected: list[dict[str, object]] = []
        after = 0
        while True:
            page = self._gateway.call("GET", f"/api/v1/runs/{run_id}/events?after_sequence={after}&limit={EVENT_PAGE_LIMIT}")
            items = page["items"]
            assert isinstance(items, list)
            collected.extend(items)
            if page["next_after_sequence"] is None:
                return collected
            after = int(str(page["next_after_sequence"]))

    def ensure_no_active_run(self) -> None:
        run = self._gateway.call("GET", "/api/v1/runs/latest")["run"]
        if isinstance(run, dict) and run["state"] in ACTIVE_RUN_STATES:
            self._gateway.call("POST", f"/api/v1/runs/{run['run_id']}/stop")
            self.wait_for("the old run to end", lambda: not self._latest_in_state_of(ACTIVE_RUN_STATES))

    def _latest_in_state_of(self, states: tuple[str, ...]) -> bool:
        run = self._gateway.call("GET", "/api/v1/runs/latest")["run"]
        return isinstance(run, dict) and run["state"] in states

    def start_run_at_first_candle(self) -> str:
        self.ensure_no_active_run()
        self.wait_for("the first published candle", lambda: self.source().get("cursor_time"))
        started = self._gateway.call("POST", "/api/v1/runs", {"instrument": self._instrument})
        run = self.wait_for("the run to be running", lambda: self._latest_in_state("running"))
        return str(run["run_id"] if "run_id" in run else started["run_id"])

    def _latest_in_state(self, state: str) -> dict[str, object] | None:
        run = self._gateway.call("GET", "/api/v1/runs/latest")["run"]
        return run if isinstance(run, dict) and run["state"] == state else None

    def check(self, strategy_id: str) -> dict[str, object]:
        first = self.wait_for("the source answer", lambda: self.source())
        if first.get("mode") != "replay" or first.get("source") != "histdata" or first.get("instrument") != self._instrument:
            raise ProbeFailure(f"source is not the replay of {self._instrument}: {first}")
        run_id = self.start_run_at_first_candle()
        finished = self.wait_for("the replay to finish", lambda: self.source() if self.source().get("state") == "finished" else None)
        counts = {timeframe: len(self.candles(timeframe)) for timeframe in TIMEFRAMES}
        if counts["M1"] != self._expected_rows:
            raise ProbeFailure(f"M1 candles {counts['M1']} differ from the {self._expected_rows} fixture rows")
        empty = [timeframe for timeframe, count in counts.items() if count == 0]
        if empty:
            raise ProbeFailure(f"no candles for {empty}")
        stored = self.wait_for("stored events", lambda: self.events(run_id))
        types = {str(event["type"]) for event in stored}
        if not types <= EXPECTED_EVENT_TYPES[strategy_id]:
            raise ProbeFailure(f"{strategy_id}: unexpected event types {sorted(types)}")
        run = self._gateway.call("GET", f"/api/v1/runs/{run_id}")
        if run.get("state") not in ACTIVE_RUN_STATES:
            raise ProbeFailure(f"the run is {run.get('state')} at the end of the data: {run}")
        self._gateway.call("POST", f"/api/v1/runs/{run_id}/stop")
        return {
            "strategy": strategy_id,
            "source_state": finished["state"],
            "candles": counts,
            "events": len(stored),
            "event_types": sorted(types),
            "first_event_text": stored[0]["content"]["text"] if isinstance(stored[0].get("content"), dict) else None,
        }


def main() -> int:
    strategy_id = sys.argv[1]
    secrets = Path(os.environ["SECRETS_DIR"])
    password = (secrets / "test-account-password").read_text()
    rows = len(Path(os.environ["FIXTURE_FILE"]).read_text().splitlines()) - 1
    gateway = Gateway(os.environ["GATEWAY_URL"])
    gateway.login(os.environ.get("ACCOUNT_NAME", "test"), password)
    probe = ReplayProbe(gateway, os.environ.get("INSTRUMENT", "EURUSD"), rows, float(os.environ.get("TIMEOUT_S", "180")))
    try:
        result = probe.check(strategy_id)
    except ProbeFailure as failure:
        print(json.dumps({"strategy": strategy_id, "failed": str(failure)}))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
