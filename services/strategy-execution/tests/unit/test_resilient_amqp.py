"""Unit tests of the reconnecting AMQP session and the backoff, with fake connections and fake time."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from pika.exceptions import AMQPConnectionError

from adapters.amqp_clients import AmqpLink, Delivery
from adapters.reconnect_backoff import ReconnectBackoff
from adapters.resilient_amqp_session import ResilientAmqpSession
from application.clock import Clock
from application.errors import StatusDeliveryError
from application.pause import Pause

QUEUE = "commands"
MAX_STEPS = 200


class FakeTime(Clock, Pause):
    def __init__(self) -> None:
        self.current = datetime(2026, 11, 20, 10, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self.current

    def wait(self, seconds: float) -> None:
        self.current += timedelta(seconds=seconds)


class FakeLink:
    def __init__(self) -> None:
        self.open = True
        self.published: list[bytes] = []
        self.subscribed: list[str] = []
        self.acknowledged: list[int] = []
        self.served: list[float] = []
        self.break_on_serve = False
        self.reject_publish = False
        self.closed = False

    @property
    def is_open(self) -> bool:
        return self.open

    def publish(self, exchange: str, routing_key: str, body: bytes) -> None:
        if not self.open:
            raise StatusDeliveryError("connection closed")
        if self.reject_publish:
            raise StatusDeliveryError("nack")
        self.published.append(body)

    def subscribe(self, queue: str, handler: Callable[[Delivery], None]) -> None:
        self.subscribed.append(queue)

    def unsubscribe(self) -> None:
        self.subscribed.clear()

    def acknowledge(self, tag: int) -> None:
        if not self.open:
            raise AMQPConnectionError("closed")
        self.acknowledged.append(tag)

    def reject(self, tag: int, *, requeue: bool) -> None:
        self.acknowledged.append(-tag)

    def reject_later(self, tag: int, delay_s: float) -> None:
        self.acknowledged.append(-tag)

    def process_events(self, time_limit_s: float) -> None:
        if self.break_on_serve:
            self.open = False
            raise AMQPConnectionError("stream lost")
        self.served.append(time_limit_s)

    def close(self) -> None:
        self.closed = True
        self.open = False


class FakeLinks:
    def __init__(self) -> None:
        self.reachable = True
        self.attempts = 0
        self.created: list[FakeLink] = []

    def connect(self) -> AmqpLink:
        self.attempts += 1
        if not self.reachable:
            raise AMQPConnectionError("refused")
        link = FakeLink()
        self.created.append(link)
        return link

    @property
    def latest(self) -> FakeLink:
        return self.created[-1]


class Setup:
    def __init__(self, max_buffered: int = 1000) -> None:
        self.time = FakeTime()
        self.links = FakeLinks()
        self.session = ResilientAmqpSession(
            self.links, self.time, self.time, ReconnectBackoff(), logging.getLogger("test"), max_buffered
        )
        self.session.open()
        self.session.subscribe(QUEUE, lambda delivery: None)

    def break_connection(self) -> None:
        self.links.latest.open = False
        self.links.reachable = False

    def serve_for(self, seconds: float) -> None:
        end = self.time.now() + timedelta(seconds=seconds)
        for _ in range(MAX_STEPS):
            if self.time.now() >= end:
                return
            before = self.time.now()
            self.session.process_events(0.5)
            if self.time.now() == before:
                self.time.wait(0.5)
        raise AssertionError("simulated time did not advance")


def test_backoff_doubles_up_to_the_maximum_and_starts_over_after_reset() -> None:
    backoff = ReconnectBackoff()

    delays = [backoff.next_delay() for _ in range(7)]
    backoff.reset()

    assert delays == [1.0, 2.0, 4.0, 8.0, 15.0, 15.0, 15.0]
    assert backoff.next_delay() == 1.0


@pytest.mark.parametrize("arguments", [(0.0, 15.0, 2.0), (2.0, 1.0, 2.0), (1.0, 15.0, 0.5)])
def test_backoff_rejects_invalid_parameters(arguments: tuple[float, float, float]) -> None:
    with pytest.raises(ValueError):
        ReconnectBackoff(*arguments)


def test_connected_session_passes_calls_through() -> None:
    setup = Setup()

    setup.session.publish("x", "k", b"one")
    setup.session.acknowledge(3)
    setup.session.process_events(0.5)

    link = setup.links.latest
    assert (link.published, link.acknowledged, link.served) == ([b"one"], [3], [0.5])
    assert setup.session.is_open is True


def test_statuses_published_while_the_broker_is_away_are_sent_in_order_after_the_reconnect() -> None:
    setup = Setup()
    setup.break_connection()

    setup.session.publish("x", "k", b"one")
    setup.session.publish("x", "k", b"two")
    assert setup.session.is_open is False
    setup.links.reachable = True
    setup.serve_for(3.0)
    setup.session.publish("x", "k", b"three")

    assert setup.links.latest.published == [b"one", b"two", b"three"]
    assert setup.session.is_open is True


def test_consuming_resumes_on_the_new_connection_after_the_buffer_was_sent() -> None:
    setup = Setup()
    setup.break_connection()
    setup.session.process_events(0.5)
    setup.session.publish("x", "k", b"during-outage")

    setup.links.reachable = True
    setup.serve_for(3.0)

    assert len(setup.links.created) == 2
    assert setup.links.latest.subscribed == [QUEUE]
    assert setup.links.latest.published == [b"during-outage"]


def test_no_connection_attempt_is_made_before_the_backoff_elapsed_and_delays_grow() -> None:
    setup = Setup()
    setup.break_connection()
    setup.session.process_events(0.5)
    started = setup.time.now()

    setup.serve_for(8.0)

    # the first attempt after the loss comes 1 s later, then 2 s, then 4 s
    assert setup.links.attempts == 1 + 3
    assert (setup.time.now() - started).total_seconds() >= 8.0


def test_connection_lost_while_serving_is_detected_and_resumed() -> None:
    setup = Setup()
    setup.links.latest.break_on_serve = True

    setup.session.process_events(0.5)
    assert setup.session.is_open is False
    setup.serve_for(2.0)

    assert setup.session.is_open is True
    assert len(setup.links.created) == 2


def test_acknowledging_on_a_lost_connection_is_ignored_because_the_broker_redelivers() -> None:
    setup = Setup()
    setup.links.latest.open = False

    setup.session.acknowledge(1)

    assert setup.links.latest.acknowledged == []
    assert setup.session.is_open is False


def test_a_failing_restore_keeps_the_unsent_messages_for_the_next_attempt() -> None:
    setup = Setup()
    setup.break_connection()
    setup.session.publish("x", "k", b"one")
    setup.links.reachable = True
    original = setup.links.connect

    def flaky() -> AmqpLink:
        link = original()
        assert isinstance(link, FakeLink)
        link.open = False
        return link

    setup.links.connect = flaky  # type: ignore[method-assign]
    setup.serve_for(1.2)
    assert setup.links.latest.published == []

    setup.links.connect = original  # type: ignore[method-assign]
    setup.serve_for(6.0)

    assert setup.links.latest.published == [b"one"]


def test_the_buffer_is_bounded_and_drops_the_oldest_message() -> None:
    setup = Setup(max_buffered=2)
    setup.break_connection()
    for body in (b"one", b"two", b"three"):
        setup.session.publish("x", "k", body)
    setup.links.reachable = True

    setup.serve_for(3.0)

    assert setup.links.latest.published == [b"two", b"three"]


def test_a_rejected_message_on_a_healthy_connection_is_raised_to_the_caller() -> None:
    setup = Setup()
    setup.links.latest.reject_publish = True

    with pytest.raises(StatusDeliveryError):
        setup.session.publish("x", "k", b"one")

    assert setup.session.is_open is True


def test_a_buffered_message_the_broker_rejects_is_dropped_and_the_rest_follows() -> None:
    setup = Setup()
    setup.break_connection()
    setup.session.publish("x", "k", b"one")
    setup.links.reachable = True
    original = setup.links.connect

    def rejecting_first() -> AmqpLink:
        link = original()
        assert isinstance(link, FakeLink)
        link.reject_publish = True
        return link

    setup.links.connect = rejecting_first  # type: ignore[method-assign]
    setup.serve_for(3.0)

    assert setup.links.latest.published == []
    assert setup.session.is_open is True


def test_loss_and_recovery_are_logged_once_per_state_change(caplog: pytest.LogCaptureFixture) -> None:
    setup = Setup()
    setup.break_connection()

    with caplog.at_level(logging.INFO, logger="test"):
        setup.serve_for(20.0)
        setup.links.reachable = True
        setup.serve_for(20.0)

    messages = [(r.levelno, r.getMessage()) for r in caplog.records]
    assert messages == [
        (logging.WARNING, "broker connection lost, reconnecting"),
        (logging.INFO, "broker connection restored"),
    ]


def test_close_does_not_reconnect_and_unsubscribe_forgets_the_subscription() -> None:
    setup = Setup()
    setup.session.unsubscribe()
    setup.break_connection()
    setup.session.process_events(0.5)
    setup.links.reachable = True
    setup.serve_for(3.0)

    assert setup.links.latest.subscribed == []

    link = setup.links.latest
    setup.session.close()
    setup.break_connection()
    setup.links.reachable = True
    setup.serve_for(5.0)

    assert link.closed is True
    assert len(setup.links.created) == 2
    assert setup.session.is_open is False


def test_requeue_calls_reach_the_connection() -> None:
    setup = Setup()

    setup.session.reject(1, requeue=False)
    setup.session.reject_later(2, 1.0)

    assert setup.links.latest.acknowledged == [-1, -2]
