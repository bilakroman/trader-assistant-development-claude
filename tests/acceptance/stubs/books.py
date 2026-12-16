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
from acceptance.oracle import (
    AGGREGATED_WITH_M3,
    M1,
    CsvFixture,
    OracleCandle,
    StreamOracle,
    format_utc,
    parse_utc,
)
from acceptance.oracleevents import OracleRunEvents

FIXTURE_NAME = "{instrument}_M1_utc.csv"
SOURCE = "histdata"
# market-data of iteration 4 serves M3 too (its default MARKET_TIMEFRAMES, docs/design-i4.md, "M3 timeframe").
AGGREGATES = AGGREGATED_WITH_M3
RUNNING = "running"
PAUSED = "paused"
FINISHED = "finished"
GENERATOR = "generator"
REPLAY = "replay"
ACTIVE_STATES = ("created", "starting", "running", "waiting_for_data", "stopping")
TERMINAL_STATES = ("stopped", "completed", "failed")
WALL_CLOCK_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


class RunConflictError(Exception):
    """A run is already active."""


class UnknownRunError(Exception):
    """No run with that id."""


class ReplayRefusedError(Exception):
    """A pause or resume where there is no replay to pause: generator mode or after `finished`."""


class CandleBook:
    """The candles of one instrument as market-data serves them at a position of the replay of the fixture.

    By default the replay has finished (every candle closed). A test may move the replay to a cursor (history
    limited to the candles published up to that M1 candle, with the aggregate in progress as an open
    candle, as market-data serves it during a replay) and limit the served timeframes (MARKET_TIMEFRAMES of
    market-data).
    """

    def __init__(self, fixture_dir: Path, instrument: str) -> None:
        """Read the fixture of instrument; the aggregates are the oracle's candles."""
        rows = CsvFixture(fixture_dir / FIXTURE_NAME.format(instrument=instrument)).rows
        self._instrument = instrument
        self._rows = rows
        self._messages = StreamOracle(rows, AGGREGATES).messages
        self._all_timeframes = frozenset((M1, *AGGREGATES))
        self._timeframes = self._all_timeframes
        self._state = FINISHED
        self._mode = REPLAY
        self._cursor: datetime | None = None
        self._view = self._view_up_to(None)

    @property
    def instrument(self) -> str:
        """The one instrument of the scenario."""
        return self._instrument

    def serves(self, instrument: str, timeframe: str) -> bool:
        """Whether the scenario has candles of instrument and timeframe."""
        return instrument == self._instrument and timeframe in self._timeframes

    def replay_at(self, state: str, cursor: datetime | None) -> None:
        """Move the replay: `finished`, or `running` at the last published M1 candle (None: none yet)."""
        if state not in (RUNNING, FINISHED):
            raise ValueError(f"unknown replay state {state}")
        if state == FINISHED and cursor is not None:
            raise ValueError("a finished replay has no cursor of its own")
        self._state = state
        self._cursor = cursor
        if state == FINISHED:
            self._view = self._view_up_to(None)
        elif cursor is None:
            self._view = {}
        else:
            self._view = self._view_up_to(cursor)

    def source_mode(self, mode: str) -> None:
        """Answer the source as `generator` (synthetic, never finishes) or `replay` mode."""
        if mode not in (GENERATOR, REPLAY):
            raise ValueError(f"unknown mode {mode}")
        self._mode = mode

    def pause_replay(self) -> None:
        """POST pause: idempotent; ReplayRefusedError in generator mode and after `finished`."""
        self._set_replay_state(PAUSED)

    def resume_replay(self) -> None:
        """POST resume: idempotent; ReplayRefusedError in generator mode and after `finished`."""
        self._set_replay_state(RUNNING)

    def _set_replay_state(self, state: str) -> None:
        if self._mode != REPLAY:
            raise ReplayRefusedError("there is no replay in generator mode")
        if self._state == FINISHED:
            raise ReplayRefusedError("the replay has finished")
        self._state = state

    def serve_only(self, timeframes: frozenset[str]) -> None:
        """Serve only these timeframes (M1 always among them, as market-data requires)."""
        if M1 not in timeframes or not timeframes <= self._all_timeframes:
            raise ValueError(f"timeframes must include M1 and be among {sorted(self._all_timeframes)}")
        self._timeframes = timeframes

    def latest(self, timeframe: str, start: str | None, end: str | None, limit: int) -> list[JsonObject]:
        """The newest `limit` candles of the half-open range (public history)."""
        return self._within(timeframe, start, end)[-limit:]

    def oldest(self, timeframe: str, start: str, end: str, limit: int) -> list[JsonObject]:
        """The oldest `limit` candles of the half-open range (internal imported candles)."""
        return self._within(timeframe, start, end)[:limit]

    def source(self) -> JsonObject:
        """The source state at the replay position."""
        if self._mode == GENERATOR:
            return {
                "mode": GENERATOR,
                "source": "synthetic",
                "instrument": self._instrument,
                "state": RUNNING,
            }
        last = format_utc(self._rows[-1].open_time)
        document: JsonObject = {
            "mode": "replay",
            "source": SOURCE,
            "instrument": self._instrument,
            "state": self._state,
            "data_first_time": format_utc(self._rows[0].open_time),
            "data_last_time": last,
        }
        if self._state == FINISHED:
            document["cursor_time"] = last
        elif self._cursor is not None:
            document["cursor_time"] = format_utc(self._cursor)
        return document

    def _view_up_to(self, cursor: datetime | None) -> dict[str, list[tuple[OracleCandle, bool]]]:
        """Per timeframe the latest version of every candle published up to the M1 candle at cursor."""
        latest: dict[str, dict[datetime, tuple[OracleCandle, bool]]] = {}
        for message in self._messages:
            candle = message.candle
            if cursor is not None and candle.timeframe == M1 and candle.open_time > cursor:
                break
            latest.setdefault(candle.timeframe, {})[candle.open_time] = (candle, message.closed)
        return {
            timeframe: [versions[key] for key in sorted(versions)] for timeframe, versions in latest.items()
        }

    def _within(self, timeframe: str, start: str | None, end: str | None) -> list[JsonObject]:
        low = parse_utc(start) if start else None
        high = parse_utc(end) if end else None
        return [
            self._json(candle, closed, position)
            for position, (candle, closed) in enumerate(self._view.get(timeframe, []), start=1)
            if (low is None or candle.open_time >= low) and (high is None or candle.open_time < high)
        ]

    def _json(self, candle: OracleCandle, closed: bool, sequence: int) -> JsonObject:
        return {
            "instrument": self._instrument,
            "timeframe": candle.timeframe,
            "open_time": format_utc(candle.open_time),
            "open": format(candle.open, "f"),
            "high": format(candle.high, "f"),
            "low": format(candle.low, "f"),
            "close": format(candle.close, "f"),
            "is_closed": closed,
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
        return self._create(self._strategy_id)

    def add_finished(self, strategy_id: str, state: str, reason: object) -> JsonObject:
        """A run of strategy_id that has already ended in state (with reason), now the latest run."""
        if state not in TERMINAL_STATES:
            raise ValueError(f"{state} is not a terminal state")
        run = self._create(strategy_id)
        return self.set_state(str(run["run_id"]), state, None if reason is None else str(reason))

    def forget_all(self) -> None:
        """No run exists any more (a new scenario)."""
        self._runs.clear()
        self._latest = None

    def _create(self, strategy_id: str) -> JsonObject:
        now = self._now()
        run_id = str(uuid.uuid4())
        self._runs[run_id] = StubRun(
            {
                "run_id": run_id,
                "strategy_id": strategy_id,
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

    def expire_all(self) -> int:
        """End every session; return how many there were."""
        count = len(self._sessions)
        self._sessions.clear()
        return count

    def logout(self, token: str | None) -> None:
        """End a session (idempotent)."""
        if token is not None:
            self._sessions.pop(token, None)
