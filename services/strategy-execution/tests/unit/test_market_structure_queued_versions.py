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

    The first minute after a lost one makes the run request the range. With `queued` the request is answered
    only after all later versions have arrived; without it, at once.
    """

    def __init__(self, lost: tuple[int, ...], queued: bool) -> None:
        self.rig = Rig()
        self._lost = lost
        self._queued = queued
        self.released: list[EventDraft] = []
        self._requests: list[HistoryRequest] = []

    def run(self) -> list[EventDraft]:
        for index, price in enumerate(PRICES):
            if index in self._lost:
                self.rig.minutes.append(m1(index, price))
                continue
            self.rig.minute(index, price)
            self._requests.extend(self.rig.run.requests())
            if not self._queued:
                self._answer()
        self._answer()
        return self.rig.drafts + self.released

    def _answer(self) -> None:
        while self._requests:
            request = self._requests.pop(0)
            candles = [c for c in self.rig.minutes if request.start <= c.open_time < request.end]
            self.released.extend(self.rig.run.on_history(request, candles))
            self._requests.extend(self.rig.run.requests())


def test_the_versions_queued_during_a_history_read_publish_every_marker_event_once_in_order() -> None:
    expected = LossScenario(lost=(2,), queued=False).run()

    drafts = LossScenario(lost=(2,), queued=True).run()

    assert expected
    assert drafts == expected


def test_a_queued_version_that_opens_a_new_lost_range_keeps_the_drafts_before_it() -> None:
    expected = LossScenario(lost=(2, 6), queued=False).run()

    scenario = LossScenario(lost=(2, 6), queued=True)
    drafts = scenario.run()

    assert expected
    assert drafts == expected
