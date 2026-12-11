"""Marker events of the module as event drafts of the run (MS-38 .. MS-40; streams.md, events rules 5, 6)."""

from __future__ import annotations

from domain.event_draft import EventContent, EventDetails, EventDraft, EventType, MarkerAction
from domain.market_structure.markers import MarkerEvent


class MarkerDrafts:
    """Turns a `MarkerEvent` into a `MARKER` draft: `event_time` = the M1 minute, timeframe = its markup."""

    def draft(self, marker: MarkerEvent, instrument: str) -> EventDraft:
        """Return the draft of `marker` for `instrument`."""
        return EventDraft(
            EventType.MARKER,
            marker.minute,
            EventContent(marker.text),
            EventDetails(
                instrument,
                marker.timeframe.value,
                marker_id=marker.marker_id,
                marker_action=MarkerAction(marker.action.value),
            ),
        )
