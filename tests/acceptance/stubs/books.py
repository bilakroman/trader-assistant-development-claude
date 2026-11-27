"""The scenario data a stub answers from: candles and events of the oracle, runs and sessions held in memory.

Candles and events come from the fixtures through the oracle (rule 2 of "Service sets"); runs and sessions are
the state a test drives through the control endpoints. Every value is validated against the contracts when it
is sent.
"""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from acceptance.jsontypes import JsonObject
from acceptance.oracle import M1, CsvFixture, OracleCandle, StreamOracle, format_utc, parse_utc
from acceptance.oracleevents import OracleRunEvents

FIXTURE_NAME = "{instrument}_M1_utc.csv"
SOURCE = "histdata"
AGGREGATES = ("M5", "M15", "H1")
ACTIVE_STATES = ("created", "starting", "running", "waiting_for_data", "stopping")
TERMINAL_STATES = ("stopped", "completed", "failed")
WALL_CLOCK_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


class RunConflictError(Exception):
    """A run is already active."""


class UnknownRunError(Exception):
    """No run with that id."""


class CandleBook:
    """The candles of one instrument as market-data serves them after the replay of the fixture finished."""

    def __init__(self, fixture_dir: Path, instrument: str) -> None:
        """Read the fixture of instrument; the aggregates are the oracle's closed candles."""
        rows = CsvFixture(fixture_dir / FIXTURE_NAME.format(instrument=instrument)).rows
        oracle = StreamOracle(rows)
        self._instrument = instrument
        self._rows = rows
        self._candles: dict[str, list[OracleCandle]] = {M1: rows}
        for timeframe in AGGREGATES:
            self._candles[timeframe] = oracle.closed(timeframe)

    @property
    def instrument(self) -> str:
        """The one instrument of the scenario."""
        return self._instrument

    def serves(self, instrument: str, timeframe: str) -> bool:
        """Whether the scenario has candles of instrument and timeframe."""
        return instrument == self._instrument and timeframe in self._candles

    def latest(self, timeframe: str, start: str | None, end: str | None, limit: int) -> list[JsonObject]:
        """The newest `limit` candles of the half-open range (public history)."""
        return self._within(timeframe, start, end)[-limit:]

    def oldest(self, timeframe: str, start: str, end: str, limit: int) -> list[JsonObject]:
        """The oldest `limit` candles of the half-open range (internal imported candles)."""
        return self._within(timeframe, start, end)[:limit]

    def source(self) -> JsonObject:
        """The source state at the end of the replay."""
        last = format_utc(self._rows[-1].open_time)
        return {
            "mode": "replay",
            "source": SOURCE,
            "instrument": self._instrument,
            "state": "finished",
            "cursor_time": last,
            "data_first_time": format_utc(self._rows[0].open_time),
            "data_last_time": last,
        }

    def _within(self, timeframe: str, start: str | None, end: str | None) -> list[JsonObject]:
        low = parse_utc(start) if start else None
        high = parse_utc(end) if end else None
        return [
            self._json(candle, position)
            for position, candle in enumerate(self._candles[timeframe], start=1)
            if (low is None or candle.open_time >= low) and (high is None or candle.open_time < high)
        ]

    def _json(self, candle: OracleCandle, sequence: int) -> JsonObject:
        return {
            "instrument": self._instrument,
            "timeframe": candle.timeframe,
            "open_time": format_utc(candle.open_time),
            "open": format(candle.open, "f"),
            "high": format(candle.high, "f"),
            "low": format(candle.low, "f"),
            "close": format(candle.close, "f"),
            "is_closed": True,
            "source": SOURCE,
            "sequence": sequence,
        }


class EventBook:
    """Stored events per run; a test registers a run of a demo strategy and the oracle supplies its events."""

    def __init__(self, fixture_dir: Path, instrument: str) -> None:
        """Compute events from the fixture of instrument."""
        self._messages = StreamOracle(
            CsvFixture(fixture_dir / FIXTURE_NAME.format(instrument=instrument)).rows
        ).messages
        self._instrument = instrument
        self._events: dict[str, list[JsonObject]] = {}

    def store_oracle_run(self, run_id: str, strategy_id: str) -> int:
        """Store the oracle's events of strategy_id under run_id; return their number."""
        self._events[run_id] = OracleRunEvents(strategy_id, self._instrument, self._messages).payloads(run_id)
        return len(self._events[run_id])

    def page(self, run_id: str, after_sequence: int, limit: int) -> JsonObject:
        """Events with sequence > after_sequence; next_after_sequence is null on the last page."""
        later = [event for event in self._events.get(run_id, []) if int(event["sequence"]) > after_sequence]
        items = later[:limit]
        more = len(later) > limit
        return {"items": items, "next_after_sequence": int(items[-1]["sequence"]) if more else None}


@dataclass
class StubRun:
    """A run held by the stub; changes only through RunBook."""

    document: JsonObject

    @property
    def active(self) -> bool:
        """Whether the run is in an active state."""
        return str(self.document["state"]) in ACTIVE_STATES


class RunBook:
    """The runs of strategy-management as the stub plays them: start, stop, latest; states set by the test."""

    def __init__(self, instrument: str, strategy_id: str, timeframe: str) -> None:
        """New runs use strategy_id on timeframe; only instrument is served."""
        self._instrument = instrument
        self._strategy_id = strategy_id
        self._timeframe = timeframe
        self._runs: dict[str, StubRun] = {}
        self._latest: str | None = None

    def serves(self, instrument: str) -> bool:
        """Whether runs may be started on instrument."""
        return instrument == self._instrument

    def start(self) -> JsonObject:
        """Create a run in state starting; RunConflictError while another run is active."""
        latest = self._latest_run()
        if latest is not None and latest.active:
            raise RunConflictError(str(latest.document["run_id"]))
        now = self._now()
        run_id = str(uuid.uuid4())
        self._runs[run_id] = StubRun(
            {
                "run_id": run_id,
                "strategy_id": self._strategy_id,
                "instrument": self._instrument,
                "timeframe": self._timeframe,
                "mode": "live",
                "state": "starting",
                "state_version": 1,
                "created_at": now,
                "updated_at": now,
            }
        )
        self._latest = run_id
        return dict(self._runs[run_id].document)

    def stop(self, run_id: str) -> JsonObject:
        """Move an active run to stopping; a stopping or terminal run is returned unchanged."""
        run = self._run(run_id)
        if run.active and run.document["state"] != "stopping":
            self._change(run, "stopping", None)
        return dict(run.document)

    def set_state(self, run_id: str, state: str, reason: str | None) -> JsonObject:
        """A state change ordered by the test (the executor's confirmation, a failure, ...)."""
        run = self._run(run_id)
        self._change(run, state, reason)
        return dict(run.document)

    def get(self, run_id: str) -> JsonObject:
        """One run; UnknownRunError when unknown."""
        return dict(self._run(run_id).document)

    def latest(self) -> JsonObject | None:
        """The latest run or None."""
        run = self._latest_run()
        return None if run is None else dict(run.document)

    def _latest_run(self) -> StubRun | None:
        return None if self._latest is None else self._runs[self._latest]

    def _run(self, run_id: str) -> StubRun:
        if run_id not in self._runs:
            raise UnknownRunError(run_id)
        return self._runs[run_id]

    def _change(self, run: StubRun, state: str, reason: str | None) -> None:
        now = self._now()
        run.document["state"] = state
        run.document["state_version"] = int(run.document["state_version"]) + 1
        run.document["updated_at"] = now
        if reason is not None:
            run.document["state_reason"] = reason
        if state == "running":
            run.document["started_at"] = now
        if state in TERMINAL_STATES:
            run.document["stopped_at"] = now

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).strftime(WALL_CLOCK_FORMAT)


class SessionBook:
    """Sessions of the stub gateway: login with the account of the run (any account when none is given)."""

    def __init__(self, account_dir: Path, idle_timeout_seconds: int) -> None:
        """Read username and password files of account_dir when they exist."""
        username_file, password_file = account_dir / "username", account_dir / "password"
        self._account = (
            (
                username_file.read_text(encoding="utf-8").strip(),
                password_file.read_text(encoding="utf-8").strip(),
            )
            if username_file.exists() and password_file.exists()
            else None
        )
        self._idle_timeout_seconds = idle_timeout_seconds
        self._sessions: dict[str, str] = {}

    @property
    def idle_timeout_seconds(self) -> int:
        """The idle timeout the stub reports."""
        return self._idle_timeout_seconds

    def login(self, username: str, password: str) -> str | None:
        """A new session token for valid credentials, otherwise None."""
        if self._account is not None and (username, password) != self._account:
            return None
        token = secrets.token_urlsafe(24)
        self._sessions[token] = username
        return token

    def username(self, token: str | None) -> str | None:
        """The user of a session token, or None when the session does not exist."""
        return None if token is None else self._sessions.get(token)

    def logout(self, token: str | None) -> None:
        """End a session (idempotent)."""
        if token is not None:
            self._sessions.pop(token, None)
