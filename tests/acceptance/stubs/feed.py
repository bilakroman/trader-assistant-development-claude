"""The market and the live events as the stub gateway plays them for web (the web set).

Two scenarios, both from the EURUSD fixture through the oracle (rule 2 of "Service sets"):

- `generator`: the fixture repeated in time (one copy per week) and labelled `synthetic`, as market-data
  serves the generator's candles: enough history for 300 M15 and 60 H1 candles, and every live M1 candle
  published in four versions (open, low, high, then the closed fixture row with the aggregates of the oracle),
  so that the last close changes inside one candle as in generator mode.
- `replay`: the fixture once, `histdata`, with the source state of a replay (cursor, `finished`).

A feed releases the scenario's messages at the pace a check sets; every released message is a `candle` frame
for the subscribers and the latest version of its candle in the REST history. `sequence` grows per
(instrument, timeframe) over every version and never falls, also across a rewind (contracts/streams.md). A run
that is `running` gets the oracle's events of its strategy for the candles released after it started; an event
is published when the closed M5 candle that decides it is released (as strategy-execution does).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from acceptance.jsontypes import JsonObject
from acceptance.oracle import (
    AGGREGATED_WITH_M3,
    M1,
    MAIN_TIMEFRAME,
    CsvFixture,
    OracleCandle,
    OracleMessage,
    StreamOracle,
    format_utc,
    parse_utc,
)
from acceptance.oracleevents import OracleRunEvents
from stubs.books import ReplayRefusedError

FIXTURE_NAME = "{instrument}_M1_utc.csv"
GENERATOR = "generator"
REPLAY = "replay"
SYNTHETIC = "synthetic"
HISTDATA = "histdata"
RUNNING = "running"
PAUSED = "paused"
FINISHED = "finished"
# The timeframes of market-data of iteration 4: M3 first among the aggregates (streams.md rule 6).
TIMEFRAMES = frozenset((M1, *AGGREGATED_WITH_M3))
GENERATOR_COPIES = 4
GENERATOR_HISTORY_COPIES = 3
GENERATOR_COPY_SHIFT = timedelta(weeks=1)
STEPS_PER_GENERATOR_ROW = 4
MAX_STEPS_PER_TICK = 200
MS_PER_S = 1000.0


class ScenarioError(ValueError):
    """A control request the scenario cannot apply."""


@dataclass(frozen=True)
class FeedStep:
    """What one tick of the feed publishes: candle versions in publication order."""

    messages: tuple[OracleMessage, ...]


class ScenarioData:
    """The steps of one scenario: per fixture row the messages of market.candles.v1, in publication order."""

    def __init__(self, rows: Sequence[OracleCandle], with_versions: bool) -> None:
        """rows in time order; with_versions adds the three in-progress M1 versions of generator mode."""
        oracle = StreamOracle(rows, AGGREGATED_WITH_M3)
        messages = oracle.messages
        starts = [index for index, message in enumerate(messages) if message.candle.timeframe == M1]
        steps: list[FeedStep] = []
        for position, start in enumerate(starts):
            end = starts[position + 1] if position + 1 < len(starts) else len(messages)
            group = tuple(messages[start:end])
            if with_versions:
                steps.extend(FeedStep((version,)) for version in self._versions(group[0].candle))
            steps.append(FeedStep(group))
        self._steps = steps
        self._rows = list(rows)
        self._steps_per_row = STEPS_PER_GENERATOR_ROW if with_versions else 1

    @property
    def steps(self) -> list[FeedStep]:
        """Every step of the scenario."""
        return self._steps

    @property
    def steps_per_row(self) -> int:
        """Steps that publish one M1 row."""
        return self._steps_per_row

    @property
    def first_time(self) -> datetime:
        """open_time of the first row."""
        return self._rows[0].open_time

    @property
    def last_time(self) -> datetime:
        """open_time of the last row."""
        return self._rows[-1].open_time

    @property
    def row_count(self) -> int:
        """Number of M1 rows."""
        return len(self._rows)

    @staticmethod
    def _versions(row: OracleCandle) -> list[OracleMessage]:
        """The M1 candle in progress: open, then down to the low, then up to the high (generator mode)."""
        opened = OracleCandle(M1, row.open_time, row.open, row.open, row.open, row.open)
        lowest = OracleCandle(M1, row.open_time, row.open, row.open, row.low, row.low)
        highest = OracleCandle(M1, row.open_time, row.open, row.high, row.low, row.high)
        return [OracleMessage(opened, False), OracleMessage(lowest, False), OracleMessage(highest, False)]


class GeneratorRows:
    """The fixture repeated in time, one copy per week, as the generator's endless data."""

    def __init__(self, rows: Sequence[OracleCandle]) -> None:
        """Repeat rows GENERATOR_COPIES times."""
        self._rows = [
            OracleCandle(
                M1, row.open_time + GENERATOR_COPY_SHIFT * copy, row.open, row.high, row.low, row.close
            )
            for copy in range(GENERATOR_COPIES)
            for row in rows
        ]
        self._history = len(rows) * GENERATOR_HISTORY_COPIES

    @property
    def rows(self) -> list[OracleCandle]:
        """Every row in time order."""
        return list(self._rows)

    @property
    def history_rows(self) -> int:
        """Rows published before the page opens."""
        return self._history


class LiveEvents:
    """The events of the runs: released ones (stored, served by REST) and pending ones of the running runs."""

    def __init__(self, instrument: str) -> None:
        """Events of instrument."""
        self._instrument = instrument
        self._released: dict[str, list[JsonObject]] = {}
        self._pending: dict[str, list[JsonObject]] = {}

    def attach(self, run_id: str, strategy_id: str, messages: Sequence[OracleMessage]) -> None:
        """The run starts now: its events are the oracle's for the messages still to come."""
        self._released.setdefault(run_id, [])
        if not any(m.closed and m.candle.timeframe == MAIN_TIMEFRAME for m in messages):
            self._pending[run_id] = []
            return
        self._pending[run_id] = OracleRunEvents(strategy_id, self._instrument, messages).payloads(run_id)

    def store_all(self, run_id: str, strategy_id: str, messages: Sequence[OracleMessage]) -> int:
        """A run over the whole data: every event of the oracle is stored at once."""
        self._released[run_id] = OracleRunEvents(strategy_id, self._instrument, messages).payloads(run_id)
        self._pending.pop(run_id, None)
        return len(self._released[run_id])

    def add_given(self, run_id: str, events: Sequence[JsonObject]) -> None:
        """Store events given by a test (served by REST in the order of their sequence)."""
        self._released.setdefault(run_id, []).extend(events)
        self._released[run_id].sort(key=lambda event: int(event["sequence"]))

    def detach(self, run_id: str) -> None:
        """The run ended: nothing more is published for it; its stored events remain."""
        self._pending.pop(run_id, None)

    def release_at(self, closed_m5: datetime) -> list[JsonObject]:
        """The events decided by the closed M5 candle that opens at closed_m5, now published."""
        moment = format_utc(closed_m5)
        published: list[JsonObject] = []
        for run_id, pending in self._pending.items():
            due = [event for event in pending if event["event_time"] == moment]
            if not due:
                continue
            self._pending[run_id] = [event for event in pending if event["event_time"] != moment]
            self._released[run_id].extend(due)
            published.extend(due)
        return published

    def page(self, run_id: str, after_sequence: int, limit: int) -> JsonObject:
        """Stored events with sequence > after_sequence; next_after_sequence is null on the last page."""
        later = [e for e in self._released.get(run_id, []) if int(e["sequence"]) > after_sequence]
        items = later[:limit]
        more = len(later) > limit
        return {"items": items, "next_after_sequence": int(items[-1]["sequence"]) if more else None}

    def stored(self, run_id: str) -> list[JsonObject]:
        """Every stored event of a run."""
        return list(self._released.get(run_id, []))


class Feed:
    """The pace of the releases: one step every step interval, from a monotonic start time."""

    def __init__(self) -> None:
        """A stopped feed."""
        self._interval_s = 0.0
        self._next_at: float | None = None
        self._remaining: int | None = None

    def start(self, step_interval_s: float, steps: int | None, now: float) -> None:
        """Release a step now and then every step_interval_s; at most steps steps (None: no limit)."""
        if step_interval_s <= 0:
            raise ScenarioError("the step interval must be positive")
        self._interval_s = step_interval_s
        self._next_at = now
        self._remaining = steps

    def stop(self) -> None:
        """Release nothing more."""
        self._next_at = None

    def postpone(self, now: float) -> None:
        """Nothing is released at now: the pace counts again from here, the paused time gives no burst."""
        if self._next_at is not None:
            self._next_at = max(self._next_at, now + self._interval_s)

    @property
    def running(self) -> bool:
        """Whether the feed releases steps."""
        return self._next_at is not None

    def due(self, now: float) -> int:
        """How many steps are due at now (and count them as released)."""
        if self._next_at is None:
            return 0
        count = 0
        while self._next_at <= now and count < MAX_STEPS_PER_TICK:
            if self._remaining is not None and self._remaining <= 0:
                self._next_at = None
                return count
            count += 1
            self._next_at += self._interval_s
            if self._remaining is not None:
                self._remaining -= 1
        return count


class MarketScenario:
    """Candles, source state and live events of the stub gateway."""

    def __init__(self, fixture_dir: Path, instrument: str) -> None:
        """Read the fixture of instrument; default: the replay scenario with the whole data published."""
        self._fixture = CsvFixture(fixture_dir / FIXTURE_NAME.format(instrument=instrument)).rows
        self._instrument = instrument
        self._sequences: dict[str, int] = {}
        self._events = LiveEvents(instrument)
        self._feed = Feed()
        self._cache: dict[str, ScenarioData] = {}
        self._mode = REPLAY
        self._data = self._scenario_data(REPLAY)
        self._position = 0
        self._view: dict[str, dict[datetime, JsonObject]] = {}
        self._replay_paused = False
        self._published = True
        self._release_quietly(len(self._data.steps))

    @property
    def instrument(self) -> str:
        """The one instrument of the scenario."""
        return self._instrument

    @property
    def events(self) -> LiveEvents:
        """The events of the runs."""
        return self._events

    def select(self, mode: str, history_rows: int | None, published: bool) -> JsonObject:
        """Start a scenario: its first history_rows rows are history (None: all; generator: three copies)."""
        if mode not in (GENERATOR, REPLAY):
            raise ScenarioError(f"unknown mode {mode}")
        data = self._scenario_data(mode)
        default_rows = GeneratorRows(self._fixture).history_rows if mode == GENERATOR else data.row_count
        rows = default_rows if history_rows is None else history_rows
        if not 0 <= rows <= data.row_count:
            raise ScenarioError(f"history_rows must be between 0 and {data.row_count}")
        if not published and (mode != REPLAY or rows != 0):
            raise ScenarioError("only a replay without history can be finished without data")
        self._feed.stop()
        self._replay_paused = False
        self._mode, self._data, self._published = mode, data, published
        self._events = LiveEvents(self._instrument)
        self._position = 0
        self._view = {}
        self._release_quietly(rows * data.steps_per_row)
        return self.source()

    def start_feed(self, row_interval_ms: int, rows: int | None, now: float) -> JsonObject:
        """Publish one fixture row every row_interval_ms (generator: in four steps); at most rows rows."""
        if not self._published:
            raise ScenarioError("a replay that finished without data publishes nothing")
        steps = None if rows is None else rows * self._data.steps_per_row
        self._feed.start(row_interval_ms / MS_PER_S / self._data.steps_per_row, steps, now)
        return self.source()

    def pause_feed(self) -> JsonObject:
        """Publish nothing more until the feed is started again."""
        self._feed.stop()
        return self.source()

    def rewind(self) -> JsonObject:
        """The replay starts again at the first row (market-data restarted with `from-start`)."""
        if self._mode != REPLAY:
            raise ScenarioError("only a replay can be rewound")
        self._replay_paused = False
        self._position = 0
        self._view = {}
        return self.source()

    def pause_replay(self) -> None:
        """The user's pause (POST pause): the feed releases nothing until resume_replay. Idempotent.

        Unlike pause_feed (a control of the checks) this is the state of the source the page reads.
        """
        self._refuse_without_replay()
        self._replay_paused = True

    def resume_replay(self) -> None:
        """POST resume: the feed goes on with the next step at its own pace. Idempotent."""
        self._refuse_without_replay()
        self._replay_paused = False

    def _refuse_without_replay(self) -> None:
        if self._mode != REPLAY:
            raise ReplayRefusedError("there is no replay in generator mode")
        if self._finished():
            raise ReplayRefusedError("the replay has finished")

    def _finished(self) -> bool:
        return self._position >= len(self._data.steps) or not self._published

    def remaining_messages(self) -> list[OracleMessage]:
        """The messages not released yet, in publication order."""
        return [message for step in self._data.steps[self._position :] for message in step.messages]

    def all_messages(self) -> list[OracleMessage]:
        """Every message of the scenario, in publication order."""
        return [message for step in self._data.steps for message in step.messages]

    def due_frames(self, now: float) -> list[JsonObject]:
        """The candle and event frames the feed publishes at now."""
        frames: list[JsonObject] = []
        if self._replay_paused:
            self._feed.postpone(now)
            return frames
        for _ in range(self._feed.due(now)):
            if self._position >= len(self._data.steps):
                self._feed.stop()
                break
            frames.extend(self._release(self._data.steps[self._position]))
            self._position += 1
        return frames

    def serves(self, instrument: str, timeframe: str) -> bool:
        """Whether the scenario has candles of instrument and timeframe."""
        return instrument == self._instrument and timeframe in TIMEFRAMES

    def latest(self, timeframe: str, start: str | None, end: str | None, limit: int) -> list[JsonObject]:
        """The newest `limit` candles of the half-open range."""
        low = parse_utc(start) if start else None
        high = parse_utc(end) if end else None
        candles = self._view.get(timeframe, {})
        inside = [
            candles[moment]
            for moment in sorted(candles)
            if (low is None or moment >= low) and (high is None or moment < high)
        ]
        return inside[-limit:]

    def source(self) -> JsonObject:
        """The source state at the position of the feed."""
        if self._mode == GENERATOR:
            return {"mode": GENERATOR, "source": SYNTHETIC, "instrument": self._instrument, "state": RUNNING}
        finished = self._finished()
        live = PAUSED if self._replay_paused else RUNNING
        document: JsonObject = {
            "mode": REPLAY,
            "source": HISTDATA,
            "instrument": self._instrument,
            "state": FINISHED if finished else live,
            "data_first_time": format_utc(self._data.first_time),
            "data_last_time": format_utc(self._data.last_time),
        }
        cursor = self._cursor()
        if cursor is not None:
            document["cursor_time"] = format_utc(cursor)
        return document

    def _scenario_data(self, mode: str) -> ScenarioData:
        if mode not in self._cache:
            self._cache[mode] = (
                ScenarioData(GeneratorRows(self._fixture).rows, with_versions=True)
                if mode == GENERATOR
                else ScenarioData(self._fixture, with_versions=False)
            )
        return self._cache[mode]

    def _cursor(self) -> datetime | None:
        m1 = self._view.get(M1, {})
        return max(m1) if m1 else None

    def _release_quietly(self, steps: int) -> None:
        for step in self._data.steps[self._position : self._position + steps]:
            self._release(step)
        self._position += steps

    def _release(self, step: FeedStep) -> list[JsonObject]:
        frames: list[JsonObject] = []
        for message in step.messages:
            candle = self._publish(message)
            frames.append({"type": "candle", "payload": candle})
            if message.closed and message.candle.timeframe == MAIN_TIMEFRAME:
                frames.extend(
                    {"type": "strategy_event", "payload": event}
                    for event in self._events.release_at(message.candle.open_time)
                )
        return frames

    def _publish(self, message: OracleMessage) -> JsonObject:
        candle = message.candle
        sequence = self._sequences.get(candle.timeframe, 0) + 1
        self._sequences[candle.timeframe] = sequence
        document: JsonObject = {
            "instrument": self._instrument,
            "timeframe": candle.timeframe,
            "open_time": format_utc(candle.open_time),
            "open": format(candle.open, "f"),
            "high": format(candle.high, "f"),
            "low": format(candle.low, "f"),
            "close": format(candle.close, "f"),
            "is_closed": message.closed,
            "source": SYNTHETIC if self._mode == GENERATOR else HISTDATA,
            "sequence": sequence,
        }
        self._view.setdefault(candle.timeframe, {})[candle.open_time] = document
        return document
