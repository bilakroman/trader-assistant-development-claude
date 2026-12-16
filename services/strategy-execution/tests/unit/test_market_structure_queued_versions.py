"""TD-19: the versions queued while a lost M1 range is read lose no marker event (AC-I9-11)."""

from __future__ import annotations

from domain.event_draft import EventDraft
from domain.history_request import HistoryRequest
from domain.timeframe import Timeframe
from tests.unit.test_market_structure_run import Rig, m1

M3, M5, H1 = Timeframe.M3, Timeframe.M5, Timeframe.H1
# Fixed threshold 50: levels are fixed, erased and a trend is set within these minutes.
PRICES = ["1000", "1100", "1000", "1100", "980", "1130", "1000", "1150", "960", "1170", "940", "1190"]


class LossScenario:
    """The minutes of `PRICES`; each minute in `lost` is missing from the stream and comes from the history.

    The first minute after a lost one makes the run request the range. Without `queued` the request is
    answered right after the version that made it, as the run loop does; with `queued` only after all later
    versions have arrived.
    """

    def __init__(self, lost: tuple[int, ...], queued: bool) -> None:
        self._rig = Rig()
        self._lost = lost
        self._queued = queued
        self._released: list[EventDraft] = []
        self._requests: list[HistoryRequest] = []

    def run(self) -> list[EventDraft]:
        for index, price in enumerate(PRICES):
            if index in self._lost:
                self._rig.minutes.append(m1(index, price))
                continue
            self._rig.m1(index, price)
            self._serve()
            for timeframe in (M3, M5, H1):
                self._rig.real(timeframe, index)
                self._serve()
        self._answer()
        return self._released

    def _serve(self) -> None:
        self._collect()
        self._requests.extend(self._rig.run.requests())
        if not self._queued:
            self._answer()

    def _answer(self) -> None:
        while self._requests:
            request = self._requests.pop(0)
            candles = [c for c in self._rig.minutes if request.start <= c.open_time < request.end]
            self._released.extend(self._rig.run.on_history(request, candles))
            self._requests.extend(self._rig.run.requests())

    def _collect(self) -> None:
        self._released.extend(self._rig.drafts)
        self._rig.drafts.clear()


def test_the_versions_queued_during_a_history_read_publish_every_marker_event_once_in_order() -> None:
    expected = LossScenario(lost=(2,), queued=False).run()

    drafts = LossScenario(lost=(2,), queued=True).run()

    assert expected
    assert drafts == expected


def test_a_queued_version_that_opens_a_new_lost_range_keeps_the_drafts_before_it() -> None:
    expected = LossScenario(lost=(2, 6), queued=False).run()

    drafts = LossScenario(lost=(2, 6), queued=True).run()

    assert expected
    assert drafts == expected
