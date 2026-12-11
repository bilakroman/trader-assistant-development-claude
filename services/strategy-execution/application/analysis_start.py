"""Port: the moment from which a strategy with a time-range warm-up analyses the market."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime


class AnalysisStart(ABC):
    """Tells where the history of a run ends and its live data begin."""

    @abstractmethod
    def moment(self) -> datetime:
        """Return the start moment (UTC): every candle complete by it belongs to the warm-up.

        Raises `HistoryUnavailableError` when the moment cannot be determined.
        """
