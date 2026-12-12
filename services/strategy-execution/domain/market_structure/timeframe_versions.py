"""The versions of one marked timeframe in a live run: expected, real, restored, late (MS-32 .. MS-36)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from domain.candle import Candle
from domain.market_structure.minute_tape import MinuteTape
from domain.market_structure.slots import TimeframeSlots
from domain.market_structure.version_builder import VersionBuilder, VersionFeed
from domain.timeframe import Timeframe
from domain.version_incident import VersionIncident, VersionIncidentKind

DEFAULT_EXPECTATIONS_KEPT = timedelta(hours=1)


class VersionOrigin(Enum):
    """What the markup took for an expected version (MS-36, completeness control)."""

    REAL = "real"
    RESTORED = "restored"
    REAL_AFTER_RESTORED = "real after restored"
    NOTHING_TO_RESTORE = "nothing to restore"


class ExpectedVersion:
    """The version of a timeframe that an M1 version makes due (rule 6: one per M1 version).

    Identity: the M1 version (minute and its place in the stream). It remembers what the M1 version
    showed, when it is due at the latest and what the markup took for it.
    """

    def __init__(self, m1: Candle, deadline: datetime | None) -> None:
        """Expect the version that follows the M1 version `m1`; `deadline` None = never judged late."""
        self._m1 = m1
        self._deadline = deadline
        self._origin: VersionOrigin | None = None

    @property
    def minute(self) -> datetime:
        """The M1 minute the version reflects."""
        return self._m1.open_time

    @property
    def origin(self) -> VersionOrigin | None:
        """What the markup took for it; None while unresolved."""
        return self._origin

    def resolve(self, origin: VersionOrigin) -> None:
        """Remember what the markup took for it."""
        self._origin = origin

    def is_due(self, moment: datetime) -> bool:
        """Tell whether it is unresolved and its deadline has passed at `moment`."""
        return self._origin is None and self._deadline is not None and self._deadline <= moment

    def is_processed(self) -> bool:
        """Tell whether a real or a restored version was taken for it."""
        return self._origin not in (None, VersionOrigin.NOTHING_TO_RESTORE)

    def is_real(self) -> bool:
        """Tell whether its real version was taken."""
        return self._origin in (VersionOrigin.REAL, VersionOrigin.REAL_AFTER_RESTORED)

    def is_late(self) -> bool:
        """Tell whether its deadline passed before the real version came (it was restored or had nothing)."""
        return self._origin in (VersionOrigin.RESTORED, VersionOrigin.NOTHING_TO_RESTORE)

    def fits(self, version: Candle, open_time: datetime) -> bool:
        """Tell whether a real version can be the one of this M1 version (lead, question 3).

        Its candle holds the minute, its close is the close of the M1 version and its range covers it.
        """
        return (
            version.open_time == open_time
            and version.close == self._m1.close
            and version.high >= self._m1.high
            and version.low <= self._m1.low
        )


class CurrentCandle:
    """The version of the current candle that the markup has taken so far (merged), for MS-6 and MS-35."""

    def __init__(self) -> None:
        """Start without a candle."""
        self._version: Candle | None = None

    @property
    def version(self) -> Candle | None:
        """The merged version taken so far, or None."""
        return self._version

    def is_older(self, version: Candle) -> bool:
        """Tell whether a version belongs to a candle older than the current one (MS-6)."""
        return self._version is not None and version.open_time < self._version.open_time

    def extends(self, version: Candle) -> bool:
        """Tell whether a version opens a newer candle or goes beyond the bounds taken (MS-35)."""
        if self._version is None or version.open_time > self._version.open_time:
            return True
        if version.open_time < self._version.open_time:
            return False
        return version.high > self._version.high or version.low < self._version.low

    def take(self, version: Candle) -> None:
        """Merge a version that the markup takes."""
        current = self._version
        if current is None or version.open_time > current.open_time:
            self._version = version
            return
        if version.open_time < current.open_time:
            return
        self._version = Candle(
            current.instrument,
            current.timeframe,
            current.open_time,
            current.open,
            max(current.high, version.high),
            min(current.low, version.low),
            version.close,
            current.is_closed or version.is_closed,
            current.sequence,
        )


@dataclass(frozen=True)
class RealVersionOutcome:
    """What a real version led to: the feeds for the markup, and whether it matched an expected version."""

    feeds: tuple[VersionFeed, ...]
    matched: bool


class TimeframeVersions:
    """Matches the real versions of one timeframe to the M1 versions, restores the missing ones.

    Rules: a real version belongs to the oldest expected version without a real one that it fits (FIFO per
    key, lead question 3); the unresolved expected versions it skips are lost and restored at once. At its
    deadline an unresolved expected version is rebuilt from the M1 candles (MS-32, MS-33). A real version
    whose expected version was already restored or found empty is late (MS-35).
    """

    def __init__(
        self,
        timeframe: Timeframe,
        tape: MinuteTape,
        builder: VersionBuilder,
        late_versions: bool,
        kept: timedelta = DEFAULT_EXPECTATIONS_KEPT,
    ) -> None:
        """Work on `timeframe` with the shared M1 tape; `late_versions` is the switch of MS-35."""
        self._timeframe = timeframe
        self._slots = TimeframeSlots(timeframe)
        self._tape = tape
        self._builder = builder
        self._late_versions = late_versions
        self._kept = kept
        self._expected: list[ExpectedVersion] = []
        self._current = CurrentCandle()
        self._incidents: list[VersionIncident] = []

    @property
    def timeframe(self) -> Timeframe:
        """The timeframe."""
        return self._timeframe

    def expect(self, m1: Candle, deadline: datetime | None) -> None:
        """Expect the version that the M1 version `m1` makes due by `deadline`."""
        self._expected.append(ExpectedVersion(m1, deadline))
        self._forget_old(m1.open_time)

    def take_history(self, version: Candle, minute: datetime) -> VersionFeed | None:
        """Take a version that needs no expectation (warm-up, unmatched).

        None when it is older than the current candle or neither extends it nor closes it: such a version
        changes nothing in the markup (MS-5), so it is not fed.
        """
        if self._current.is_older(version):
            return None
        if not version.is_closed and not self._current.extends(version):
            return None
        self._current.take(version)
        return VersionFeed(version, minute)

    def take_unmatched(self, version: Candle, minute: datetime) -> VersionFeed | None:
        """Take a real version that fits no expected version (for example the close after a data gap)."""
        return self.take_history(version, minute)

    def on_real(self, version: Candle) -> RealVersionOutcome:
        """Take a real version of the timeframe; return what goes into the markup."""
        if self._current.is_older(version):
            self._note_if_late(self._matching(version))
            return RealVersionOutcome((), True)
        index = self._matching(version)
        if index is None:
            return RealVersionOutcome((), False)
        expected = self._expected[index]
        self._note_if_late(index)
        if any(later.is_real() for later in self._expected[index + 1 :]):
            return RealVersionOutcome((), True)
        feeds = [
            feed
            for skipped in self._expected[:index]
            if skipped.origin is None
            for feed in self._restore(skipped)
        ]
        if not expected.is_late():
            expected.resolve(VersionOrigin.REAL)
            feeds.append(self._take(version, expected.minute))
            return RealVersionOutcome(tuple(feeds), True)
        feeds.extend(self._late(version, expected, self._expected[index + 1 :]))
        return RealVersionOutcome(tuple(feeds), True)

    def incidents(self) -> list[VersionIncident]:
        """Return and forget the missed, late and recovered versions seen since the last call."""
        incidents, self._incidents = self._incidents, []
        return incidents

    def expire(self, moment: datetime) -> list[VersionFeed]:
        """Restore every unresolved expected version whose deadline passed at `moment` (MS-33)."""
        return [
            feed for expected in self._expected if expected.is_due(moment) for feed in self._restore(expected)
        ]

    def restore_before(self, minute: datetime) -> list[VersionFeed]:
        """Restore every unresolved expected version of a minute before `minute` (they are lost)."""
        return [
            feed
            for expected in self._expected
            if expected.origin is None and expected.minute < minute
            for feed in self._restore(expected)
        ]

    def first_unresolved(self) -> datetime | None:
        """Return the minute of the oldest unresolved expected version, or None (MS-31)."""
        for expected in self._expected:
            if expected.origin is None:
                return expected.minute
        return None

    def origin(self, minute: datetime) -> VersionOrigin | None:
        """Return what the markup took for the last expected version of `minute` (MS-36), None if unknown."""
        origins = [expected.origin for expected in self._expected if expected.minute == minute]
        return origins[-1] if origins else None

    def _matching(self, version: Candle) -> int | None:
        for index, expected in enumerate(self._expected):
            if not expected.is_real() and expected.fits(version, self._slots.open_of(expected.minute)):
                return index
        return None

    def _note_if_late(self, index: int | None) -> None:
        if index is not None and self._expected[index].is_late():
            self._note(VersionIncidentKind.LATE, self._expected[index])

    def _note(self, kind: VersionIncidentKind, expected: ExpectedVersion) -> None:
        self._incidents.append(VersionIncident(kind, self._timeframe, expected.minute))

    def _late(
        self, version: Candle, expected: ExpectedVersion, later: list[ExpectedVersion]
    ) -> list[VersionFeed]:
        if not self._late_versions or not self._current.extends(version):
            return []
        expected.resolve(VersionOrigin.REAL_AFTER_RESTORED)
        feeds = [self._take(version, expected.minute)]
        restored = [item for item in later if item.origin is VersionOrigin.RESTORED]
        if restored:
            feeds.extend(self._recomputed(restored[-1].minute))
        return feeds

    def _recomputed(self, minute: datetime) -> list[VersionFeed]:
        version = self._rebuilt(minute)
        if version is None or not self._current.extends(version):
            return []
        return [self._take(version, minute)]

    def _restore(self, expected: ExpectedVersion) -> list[VersionFeed]:
        self._note(VersionIncidentKind.MISSED, expected)
        version = self._rebuilt(expected.minute)
        if version is None or self._current.is_older(version):
            expected.resolve(VersionOrigin.NOTHING_TO_RESTORE)
            return []
        expected.resolve(VersionOrigin.RESTORED)
        self._note(VersionIncidentKind.RECOVERED, expected)
        return [self._take(version, expected.minute)]

    def _rebuilt(self, minute: datetime) -> Candle | None:
        minutes = self._tape.between(self._slots.open_of(minute), minute)
        return self._builder.rebuilt(self._timeframe, self._current.version, minutes, minute)

    def _take(self, version: Candle, minute: datetime) -> VersionFeed:
        self._current.take(version)
        return VersionFeed(version, minute)

    def _forget_old(self, newest: datetime) -> None:
        boundary = newest - self._kept
        while self._expected and self._expected[0].minute < boundary and self._expected[0].origin is not None:
            self._expected.pop(0)
