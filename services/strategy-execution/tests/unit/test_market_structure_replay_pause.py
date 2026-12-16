"""A pause of the replay changes nothing in a run of the module (AC-I9-12; design-i9, Replay pause 4)."""

from __future__ import annotations

from datetime import datetime, timedelta

from application.clock import Clock
from application.live_supervisor import LiveSupervisor
from domain.candle import Candle
from domain.event_draft import EventDraft
from domain.timeframe import Timeframe
from tests.fakes import FakeRangeHistory
from tests.unit.test_market_structure_queued_versions import PRICES
from tests.unit.test_market_structure_run import INSTRUMENT, Rig, aggregate, m1, published

M3, M5, H1 = Timeframe.M3, Timeframe.M5, Timeframe.H1
# Far longer than the deadline of any version (2/3 of the 3 s between versions).
PAUSE = timedelta(hours=1)
PAUSE_AFTER = 5


class FakeClock(Clock):
    """The wall clock of the run, moved by the test."""

    def __init__(self) -> None:
        self.instant = published(0)

    def now(self) -> datetime:
        return self.instant


class Replay:
    """A run fed version by version under its supervisor; the replay can stand still between two minutes."""

    def __init__(self) -> None:
        self.rig = Rig()
        self.clock = FakeClock()
        self.history = FakeRangeHistory({})
        self.supervisor = LiveSupervisor(self.history, self.clock, INSTRUMENT)
        self.shift = timedelta(0)
        self.drafts: list[EventDraft] = []

    def play(self, indexes: range) -> None:
        for index in indexes:
            candle: Candle = m1(index, PRICES[index], produced=published(index, self.shift))
            self.rig.minutes.append(candle)
            self._take(candle)
            for timeframe in (M3, M5, H1):
                produced = published(index, self.shift + timedelta(milliseconds=10))
                self._take(aggregate(timeframe, self.rig.minutes, index, produced))

    def pause(self, polls: int = 4) -> None:
        """Poll without a candle while the wall clock runs on; the replay resumes after it."""
        newest = self.clock.instant
        for poll in range(1, polls + 1):
            self.clock.instant = newest + PAUSE * poll / polls
            self.drafts.extend(self.supervisor.on_idle(self.rig.run))
        self.shift += PAUSE

    def _take(self, candle: Candle) -> None:
        assert candle.produced_at is not None
        self.clock.instant = candle.produced_at
        self.drafts.extend(self.rig.run.on_version(candle))
        self.drafts.extend(self.supervisor.after_candle(self.rig.run))


def test_a_pause_longer_than_any_deadline_changes_no_event_and_asks_for_nothing() -> None:
    steady = Replay()
    steady.play(range(len(PRICES)))
    paused = Replay()
    paused.play(range(PAUSE_AFTER))

    paused.pause()
    paused.play(range(PAUSE_AFTER, len(PRICES)))

    assert steady.drafts
    assert paused.drafts == steady.drafts
    assert paused.rig.run.version_incidents() == []
    assert paused.history.requests == []
    assert paused.rig.run.synchronized_moment() == steady.rig.run.synchronized_moment()


def test_a_run_started_during_a_pause_waits_and_then_goes_on_as_without_it() -> None:
    steady = Replay()
    steady.play(range(len(PRICES)))
    paused = Replay()

    paused.pause()

    assert paused.drafts == []
    paused.play(range(len(PRICES)))
    assert paused.drafts == steady.drafts
    assert paused.rig.run.version_incidents() == []
    assert paused.history.requests == []
