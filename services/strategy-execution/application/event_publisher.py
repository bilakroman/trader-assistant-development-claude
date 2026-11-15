"""Port: delivery of strategy events."""

from __future__ import annotations

from abc import ABC, abstractmethod

from domain.run import StrategyEvent


class EventPublisher(ABC):
    """Publishes events to the event stream."""

    @abstractmethod
    def publish(self, event: StrategyEvent) -> None:
        """Deliver the event; raise `EventPublishError` when it was not acknowledged."""

    @abstractmethod
    def close(self) -> None:
        """Release the resources of the publisher."""
