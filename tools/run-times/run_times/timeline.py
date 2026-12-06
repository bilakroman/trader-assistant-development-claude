"""Time slices of a run: each slice belongs to the innermost open block, so no time is counted twice."""

from __future__ import annotations

from dataclasses import dataclass

from run_times.journal import Journal

UNACCOUNTED = "unaccounted"


@dataclass(frozen=True)
class BlockTime:
    """The own time of one block name: all its spans, without the time of the blocks inside them."""

    name: str
    count: int
    seconds: float


class BlockTimeline:
    """The own time of every block name and the time that no block covers."""

    def __init__(self, journal: Journal) -> None:
        """Cut the run into slices at every begin and end and give each slice to one owner."""
        self._total = (journal.end - journal.begin).total_seconds()
        spans = journal.spans
        points = sorted({journal.begin, journal.end, *(s.begin for s in spans), *(s.end for s in spans)})
        own: dict[str, float] = {}
        unaccounted = 0.0
        for start, stop in zip(points, points[1:], strict=False):
            seconds = (stop - start).total_seconds()
            covering = [s for s in spans if s.begin <= start and s.end >= stop]
            if not covering:
                unaccounted += seconds
                continue
            owner = max(covering, key=lambda s: (s.depth, s.begin))
            own[owner.name] = own.get(owner.name, 0.0) + seconds
        counts: dict[str, int] = {}
        order: list[str] = []
        for span in spans:
            if span.name not in counts:
                order.append(span.name)
            counts[span.name] = counts.get(span.name, 0) + 1
        self._blocks = [BlockTime(name, counts[name], own.get(name, 0.0)) for name in order]
        self._unaccounted = unaccounted

    @property
    def total_seconds(self) -> float:
        """Length of the whole run."""
        return self._total

    @property
    def unaccounted_seconds(self) -> float:
        """Time covered by no block."""
        return self._unaccounted

    @property
    def blocks(self) -> list[BlockTime]:
        """Block names in the order of their first begin."""
        return list(self._blocks)

    def share(self, seconds: float) -> float:
        """Percent of the run that `seconds` make."""
        return 100.0 * seconds / self._total if self._total > 0 else 0.0
