"""The rule of the lead: when heavy work is held back and when all work pauses."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from usage_limit.model import UsageLimitError

HOLD_HEAVY_PERCENTAGE = 85.0
PAUSE_PERCENTAGE = 90.0


class UsageLevel(Enum):
    """What the lead may do at the current five-hour usage."""

    NORMAL = "normal"
    HOLD_HEAVY = "hold-heavy"
    PAUSE = "pause"


@dataclass(frozen=True)
class UsagePolicy:
    """Thresholds of the five-hour window, in percent."""

    hold_heavy: float = HOLD_HEAVY_PERCENTAGE
    pause: float = PAUSE_PERCENTAGE

    def __post_init__(self) -> None:
        """Reject thresholds in the wrong order."""
        if not 0 < self.hold_heavy <= self.pause:
            raise UsageLimitError(
                f"thresholds must satisfy 0 < hold-heavy <= pause: {self.hold_heavy}, {self.pause}"
            )

    def level(self, used_percentage: float) -> UsageLevel:
        """Return the level that applies at `used_percentage`."""
        if used_percentage >= self.pause:
            return UsageLevel.PAUSE
        if used_percentage >= self.hold_heavy:
            return UsageLevel.HOLD_HEAVY
        return UsageLevel.NORMAL
