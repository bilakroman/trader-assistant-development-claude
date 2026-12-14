"""Forward-compatibility input that the stub sends on purpose, outside the contract (AC-I9-17).

A consumer must draw an event whose `details.timeframe` it does not know on every chart timeframe
(ws-protocol.md, "Which markers are drawn"), while the producer's schema names only the known values.
The stub validates everything it sends. For the events of the one control call that declares them, and only
for their `details.timeframe`, the value is left out of that validation; the rest of each event and every
other event are judged as before.
"""

from __future__ import annotations

from collections.abc import Iterable

EVENT_ID_KEY = "event_id"
DETAILS_KEY = "details"
TIMEFRAME_KEY = "timeframe"


class ToleratedTimeframes:
    """The events whose `details.timeframe` the validation does not judge."""

    def __init__(self) -> None:
        """Nothing is tolerated."""
        self._event_ids: set[str] = set()

    def allow(self, event_ids: Iterable[str]) -> None:
        """Do not judge the timeframe of these events."""
        self._event_ids.update(event_ids)

    def clear(self) -> None:
        """Tolerate nothing."""
        self._event_ids.clear()

    def without(self, body: object) -> object:
        """body as the contract judges it: the declared events without their timeframe; body is unchanged."""
        if not self._event_ids:
            return body
        return self._stripped(body)

    def _stripped(self, node: object) -> object:
        if isinstance(node, list):
            return [self._stripped(item) for item in node]
        if not isinstance(node, dict):
            return node
        copy = {key: self._stripped(value) for key, value in node.items()}
        details = copy.get(DETAILS_KEY)
        if isinstance(details, dict) and str(copy.get(EVENT_ID_KEY)) in self._event_ids:
            copy[DETAILS_KEY] = {key: value for key, value in details.items() if key != TIMEFRAME_KEY}
        return copy
