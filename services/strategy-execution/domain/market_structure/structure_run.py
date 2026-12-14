"""The live run of the market structure module: the M1 clock, deadlines, recovery, synchronization."""

from __future__ import annotations

from datetime import datetime, timedelta

from domain.candle import Candle
from domain.event_draft import EventDraft
from domain.history_request import HistoryPurpose, HistoryRequest
from domain.live_supervision import LiveSupervision
from domain.market_structure.marker_drafts import MarkerDrafts
from domain.market_structure.market_structure import MarketStructure
from domain.market_structure.minute_tape import MinuteTape
from domain.market_structure.run_settings import DeadlineFraction
from domain.market_structure.slots import M1_STEP
from domain.market_structure.timeframe_versions import TimeframeVersions, VersionOrigin
from domain.market_structure.version_builder import VersionFeed
from domain.timeframe import Timeframe
from domain.version_incident import VersionIncident


class StructureRun(LiveSupervision):
    """Feeds the live versions of H1, M5 and M3 into the structure on the clock of M1 (MS-29 .. MS-36).

    - Every M1 version makes one version of each marked timeframe due (streams.md, candles rule 6); its
      deadline is `produced_at` of the M1 version + the deadline fraction x the interval between the last
      two M1 versions (MS-33; no deadline before an interval is known).
    - The stream moment is the newest `produced_at` seen, or the instant of `on_moment` while no candle
      arrives; at that moment the due versions without a real one are rebuilt from M1 (MS-32).
    - A jump of the M1 sequence by more than one is a loss in the stream: the lost M1 range is requested
      from the history, and everything after it waits for the answer.
    - Drafts are released only up to the synchronized moment, by the minute of the version that produced
      them: no state past a version that is not yet resolved, or past a loss not yet recovered (MS-31).
    """

    def __init__(
        self,
        structure: MarketStructure,
        versions: tuple[TimeframeVersions, ...],
        tape: MinuteTape,
        deadline: DeadlineFraction,
        drafts: MarkerDrafts,
    ) -> None:
        """Share the structure, the per-timeframe versions and the tape with the warm-up."""
        self._structure = structure
        self._versions = {item.timeframe: item for item in versions}
        self._tape = tape
        self._deadline = deadline
        self._drafts = drafts
        self._moment: datetime | None = None
        self._interval: timedelta | None = None
        self._last_m1: Candle | None = None
        self._held: list[Candle] = []
        self._deferred: Candle | None = None
        self._queued: list[Candle] = []
        self._requests: list[HistoryRequest] = []
        self._pending: list[tuple[datetime, EventDraft]] = []
        self._instrument = ""

    def on_version(self, candle: Candle) -> list[EventDraft]:
        """Take one live version of M1, M3, M5 or H1 in the order of the topic; return the released drafts."""
        self._instrument = candle.instrument
        if self._deferred is not None:
            self._queued.append(candle)
            return []
        self._take(candle)
        return self._release()

    def on_moment(self, moment: datetime) -> list[EventDraft]:
        """Take the current instant while no candle arrives; return the released drafts."""
        self._advance(moment)
        return self._release()

    def requests(self) -> list[HistoryRequest]:
        """Return and forget the M1 ranges to read from the history."""
        requests, self._requests = self._requests, []
        return requests

    def on_history(self, request: HistoryRequest, candles: list[Candle]) -> list[EventDraft]:
        """Take the M1 candles of a lost range; go on with what waited for them."""
        deferred = self._deferred
        if deferred is None or request.timeframe is not Timeframe.M1:
            return self._release()
        self._deferred = None
        for candle in sorted(candles, key=lambda item: item.open_time):
            if request.start <= candle.open_time < request.end:
                self._accept_m1(candle, self._moment)
        self._match_held()
        for versions in self._versions.values():
            self._apply(versions.restore_before(deferred.open_time))
        self._accept_m1(deferred, self._deadline_of(deferred))
        # what a queued version releases is no longer pending: it must be returned here, or it is lost (TD-19)
        released = self._release()
        queued, self._queued = self._queued, []
        for candle in queued:
            released.extend(self.on_version(candle))
        return released

    def version_incidents(self) -> list[VersionIncident]:
        """Return and forget the missed, late and recovered versions of all timeframes."""
        return [incident for versions in self._versions.values() for incident in versions.incidents()]

    def synchronized_moment(self) -> datetime | None:
        """Return the newest M1 minute up to which every timeframe is resolved (MS-31), None before any."""
        if self._last_m1 is None:
            return None
        bound = self._horizon()
        if bound is None:
            return self._last_m1.open_time
        return min(bound - M1_STEP, self._last_m1.open_time)

    def completeness(self, timeframe: Timeframe, minute: datetime) -> VersionOrigin | None:
        """Return whether the real or a restored version of `minute` was taken (MS-36), None if unknown."""
        return self._versions[timeframe].origin(minute)

    def _take(self, candle: Candle) -> None:
        self._advance(candle.produced_at)
        if candle.timeframe == Timeframe.M1:
            self._on_m1(candle)
            return
        versions = self._versions[Timeframe(candle.timeframe)]
        outcome = versions.on_real(candle)
        if not outcome.matched:
            self._held.append(candle)
        self._apply(outcome.feeds)

    def _on_m1(self, candle: Candle) -> None:
        lost = self._lost_range(candle)
        self._measure(candle)
        if lost is not None:
            self._deferred = candle
            self._requests.append(lost)
            return
        self._flush_held()
        self._accept_m1(candle, self._deadline_of(candle))

    def _accept_m1(self, candle: Candle, deadline: datetime | None) -> None:
        self._tape.record(candle)
        if self._last_m1 is None or candle.open_time >= self._last_m1.open_time:
            self._last_m1 = candle
        for versions in self._versions.values():
            versions.expect(candle, deadline)

    def _lost_range(self, candle: Candle) -> HistoryRequest | None:
        last = self._last_m1
        if last is None or candle.sequence <= last.sequence + 1:
            return None
        start = last.open_time if not last.is_closed else last.open_time + M1_STEP
        if start >= candle.open_time:
            return None
        purpose = (
            HistoryPurpose.MISSING_CANDLE
            if candle.open_time > last.open_time + M1_STEP
            else HistoryPurpose.MISSING_VERSION
        )
        return HistoryRequest(Timeframe.M1, start, candle.open_time, purpose)

    def _measure(self, candle: Candle) -> None:
        previous = self._last_m1
        if previous is None or previous.produced_at is None or candle.produced_at is None:
            return
        if candle.produced_at > previous.produced_at:
            self._interval = candle.produced_at - previous.produced_at

    def _deadline_of(self, candle: Candle) -> datetime | None:
        if candle.produced_at is None or self._interval is None:
            return None
        return candle.produced_at + self._deadline.of(self._interval)

    def _advance(self, moment: datetime | None) -> None:
        if moment is None or (self._moment is not None and moment <= self._moment):
            return
        self._moment = moment
        for versions in self._versions.values():
            self._apply(versions.expire(moment))

    def _match_held(self) -> None:
        held, self._held = self._held, []
        for candle in held:
            versions = self._versions[Timeframe(candle.timeframe)]
            outcome = versions.on_real(candle)
            if not outcome.matched:
                self._take_unmatched(candle)
            self._apply(outcome.feeds)

    def _flush_held(self) -> None:
        held, self._held = self._held, []
        for candle in held:
            self._take_unmatched(candle)

    def _take_unmatched(self, candle: Candle) -> None:
        minute = self._last_m1.open_time if self._last_m1 is not None else candle.open_time
        feed = self._versions[Timeframe(candle.timeframe)].take_unmatched(candle, minute)
        if feed is not None:
            self._apply((feed,))

    def _apply(self, feeds: tuple[VersionFeed, ...] | list[VersionFeed]) -> None:
        for feed in feeds:
            update = self._structure.on_version(feed.candle, feed.minute)
            self._pending.extend(
                (feed.minute, self._drafts.draft(marker, self._instrument)) for marker in update.markers
            )

    def _horizon(self) -> datetime | None:
        bounds = [
            minute
            for minute in (versions.first_unresolved() for versions in self._versions.values())
            if minute is not None
        ]
        if self._held and self._last_m1 is not None:
            bounds.append(self._last_m1.open_time)
        if self._deferred is not None and self._last_m1 is not None:
            bounds.append(self._last_m1.open_time + M1_STEP)
        return min(bounds) if bounds else None

    def _release(self) -> list[EventDraft]:
        bound = self._horizon()
        released = [draft for minute, draft in self._pending if bound is None or minute < bound]
        self._pending = [
            (minute, draft) for minute, draft in self._pending if bound is not None and minute >= bound
        ]
        return released
