"""Memory of the strategy `market-structure` (design-i7 item 7): a warm-up month and a live month.

Run in the dev image from the service directory: `python -m tests.memory.measure_market_structure [days]`.
A seeded random walk of M1 closed candles (as in a replay, streams.md rule 8) is aggregated into M3, M5 and
H1 versions as `market-data` publishes them; the warm-up reads a month of history, then every live version
goes through the strategy. It prints the peak of `tracemalloc`, the time and the counts.
"""

from __future__ import annotations

import random
import sys
import time
import tracemalloc
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from domain.candle import Candle
from domain.candle_windows import CandleWindows
from domain.history_request import HistoryRequest
from domain.market_structure.run_settings import RunSettings
from domain.market_structure.strategy import MarketStructureStrategy
from domain.market_structure.version_builder import VersionBuilder
from domain.strategy_context import StrategyContext
from domain.timeframe import Timeframe

SEED = 7
START = datetime(2026, 2, 2, 0, 0, tzinfo=UTC)
STEP = Decimal("0.00010")
PUBLISH_GAP = timedelta(milliseconds=200)
AGGREGATES = (Timeframe.M3, Timeframe.M5, Timeframe.H1)
DEFAULT_LIVE_DAYS = 30


class RandomWalk:
    """M1 closed candles of a seeded random walk, five-day weeks (weekends have no candles)."""

    def __init__(self, seed: int) -> None:
        """Seed the walk."""
        self._random = random.Random(seed)
        self._price = Decimal("1.10000")
        self._sequence = 0

    def minutes(self, first: datetime, last: datetime) -> list[Candle]:
        """Return the candles of the minutes in [first, last)."""
        candles = []
        moment = first
        while moment < last:
            if moment.weekday() < 5:
                candles.append(self._candle(moment))
            moment += timedelta(minutes=1)
        return candles

    def _candle(self, moment: datetime) -> Candle:
        open_ = self._price
        path = [open_ + STEP * self._random.randint(-3, 3) for _ in range(3)]
        self._price = path[-1]
        self._sequence += 1
        return Candle(
            "EURUSD",
            "M1",
            moment,
            open_,
            max(open_, *path),
            min(open_, *path),
            path[-1],
            True,
            self._sequence,
        )


class Aggregator:
    """The versions of M3, M5 and H1 after each M1 candle, as `market-data` publishes them."""

    def __init__(self) -> None:
        """Start without candles."""
        self._builder = VersionBuilder()
        self._current: dict[Timeframe, Candle] = {}
        self._sequence = 0

    def after(self, m1: Candle) -> list[Candle]:
        """Return the versions that follow `m1`."""
        versions = []
        for timeframe in AGGREGATES:
            version = self._builder.rebuilt(timeframe, self._current.get(timeframe), [m1], m1.open_time)
            if version is None:
                continue
            self._current[timeframe] = version
            versions.append(version)
        return versions


class Measurement:
    """Warm-up on a month, then `live_days` of live versions through the strategy."""

    def __init__(self, live_days: int) -> None:
        """Generate the data."""
        walk = RandomWalk(SEED)
        self._history = walk.minutes(START - timedelta(days=30), START)
        self._live = walk.minutes(START, START + timedelta(days=live_days))
        self._history_by_timeframe = self._closed_aggregates(self._history)

    def run(self) -> None:
        """Measure and print."""
        tracemalloc.start()
        began = time.monotonic()
        strategy = MarketStructureStrategy(RunSettings())
        warm_up = strategy.time_range_warm_up()
        pending = list(warm_up.first_requests(START))
        requests = 0
        while pending:
            request = pending.pop(0)
            requests += 1
            pending.extend(warm_up.on_history(request, self._answer(request)))
        snapshot = warm_up.finish()
        warmed = time.monotonic()
        _, warm_up_peak = tracemalloc.get_traced_memory()
        context = StrategyContext(CandleWindows(strategy.history))
        aggregator = Aggregator()
        events = 0
        versions = 0
        produced = datetime.now(UTC)
        for m1 in self._live:
            for candle in (m1, *aggregator.after(m1)):
                produced += PUBLISH_GAP
                versions += 1
                events += len(
                    strategy.on_candle(Candle(**{**candle.__dict__, "produced_at": produced}), context)
                )
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print(
            f"warm-up: requests={requests} history_m1={len(self._history)} snapshot_events={len(snapshot)} "
            f"seconds={warmed - began:.1f} peak_mib={warm_up_peak / 2**20:.1f}"
        )
        print(
            f"live: m1={len(self._live)} versions={versions} events={events} seconds={time.monotonic() - warmed:.1f}"
        )
        print(f"memory: current_mib={current / 2**20:.1f} peak_mib={peak / 2**20:.1f}")

    def _answer(self, request: HistoryRequest) -> list[Candle]:
        source = (
            self._history
            if request.timeframe is Timeframe.M1
            else self._history_by_timeframe[request.timeframe]
        )
        return [candle for candle in source if request.start <= candle.open_time < request.end]

    @staticmethod
    def _closed_aggregates(minutes: list[Candle]) -> dict[Timeframe, list[Candle]]:
        closed: dict[Timeframe, dict[datetime, Candle]] = {timeframe: {} for timeframe in AGGREGATES}
        aggregator = Aggregator()
        for m1 in minutes:
            for version in aggregator.after(m1):
                closed[Timeframe(version.timeframe)][version.open_time] = version
        return {
            timeframe: [candle for candle in by_time.values() if candle.is_closed]
            for timeframe, by_time in closed.items()
        }


if __name__ == "__main__":
    Measurement(int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_LIVE_DAYS).run()
