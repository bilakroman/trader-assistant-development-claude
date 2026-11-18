"""Structural views of the AMQP session, so the reporter and the consumer can be tested with fakes."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Delivery:
    """One message taken from the command queue."""

    tag: int
    body: bytes


class AmqpPublisher(Protocol):
    """Publishes a persistent message and returns after the broker confirmed it."""

    def publish(self, exchange: str, routing_key: str, body: bytes) -> None:
        """Send; raise `StatusDeliveryError` when the broker did not confirm or could not route it."""
        ...


class AmqpCommandChannel(Protocol):
    """The calls the command consumer uses."""

    @property
    def is_open(self) -> bool:
        """Tell whether the connection is usable."""
        ...

    def subscribe(self, queue: str, handler: Callable[[Delivery], None]) -> None:
        """Start consuming, one unacknowledged message at a time."""
        ...

    def unsubscribe(self) -> None:
        """Stop receiving new messages."""
        ...

    def acknowledge(self, tag: int) -> None:
        """Acknowledge a processed message."""
        ...

    def reject(self, tag: int, *, requeue: bool) -> None:
        """Reject a message; without requeue the broker dead-letters it."""
        ...

    def reject_later(self, tag: int, delay_s: float) -> None:
        """Requeue a message after a delay."""
        ...

    def process_events(self, time_limit_s: float) -> None:
        """Serve the connection (deliveries, heartbeats, timers) for up to the time limit."""
        ...


class AmqpLink(AmqpPublisher, AmqpCommandChannel, Protocol):
    """One open broker connection that can also be closed."""

    def close(self) -> None:
        """Close the connection; one that is already gone is not an error."""
        ...


class AmqpLinkSource(Protocol):
    """Opens broker connections."""

    def connect(self) -> AmqpLink:
        """Open a new connection; raise when the broker cannot be reached."""
        ...
