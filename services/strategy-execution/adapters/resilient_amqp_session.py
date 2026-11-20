"""An AMQP session that survives broker outages: it reconnects, resumes consuming and keeps statuses."""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Callable
from datetime import timedelta

from adapters.amqp_clients import AmqpCommandChannel, AmqpLink, AmqpLinkSource, AmqpPublisher, Delivery
from adapters.amqp_session import AmqpError
from adapters.reconnect_backoff import ReconnectBackoff
from application.clock import Clock
from application.errors import StatusDeliveryError
from application.pause import Pause

MAX_BUFFERED_MESSAGES = 1000

_Message = tuple[str, str, bytes]
_Subscription = tuple[str, Callable[[Delivery], None]]


class ResilientAmqpSession(AmqpPublisher, AmqpCommandChannel):
    """Wraps broker connections obtained from a source; all calls must come from one thread.

    While the broker is away, published messages wait in a bounded buffer and leave in order after the
    reconnect, before consuming resumes. Messages that were delivered but not acknowledged are redelivered
    by the broker; the command handlers are idempotent.
    """

    def __init__(
        self,
        links: AmqpLinkSource,
        clock: Clock,
        pause: Pause,
        backoff: ReconnectBackoff,
        logger: logging.Logger,
        max_buffered: int = MAX_BUFFERED_MESSAGES,
    ) -> None:
        """Receive the connection source, time ports, backoff and logger; nothing is opened yet."""
        self._links = links
        self._clock = clock
        self._pause = pause
        self._backoff = backoff
        self._logger = logger
        self._buffer: deque[_Message] = deque()
        self._max_buffered = max_buffered
        self._link: AmqpLink | None = None
        self._subscription: _Subscription | None = None
        self._down = False
        self._closed = False
        self._next_attempt = self._clock.now()

    @property
    def is_open(self) -> bool:
        """Tell whether a usable connection exists."""
        return self._link is not None and self._link.is_open

    def open(self) -> None:
        """Connect for the first time; an unreachable broker is an error here."""
        self._link = self._links.connect()

    def close(self) -> None:
        """Stop consuming and close the connection; no reconnect follows."""
        self._closed = True
        self._subscription = None
        self._drop_link()

    def publish(self, exchange: str, routing_key: str, body: bytes) -> None:
        """Send and wait for the confirmation, or keep the message for after the reconnect."""
        message = (exchange, routing_key, body)
        self._notice_dead_link()
        if self._link is None:
            self._keep(message)
            return
        try:
            self._link.publish(*message)
        except StatusDeliveryError:
            if self._link.is_open:
                raise
            self._lose()
            self._keep(message)
        except AmqpError:
            self._lose()
            self._keep(message)

    def subscribe(self, queue: str, handler: Callable[[Delivery], None]) -> None:
        """Start consuming; the subscription is renewed after every reconnect."""
        self._subscription = (queue, handler)
        self._guarded(lambda link: link.subscribe(queue, handler))

    def unsubscribe(self) -> None:
        """Stop consuming and do not resume after a reconnect."""
        self._subscription = None
        self._guarded(lambda link: link.unsubscribe())

    def acknowledge(self, tag: int) -> None:
        """Acknowledge; a lost connection makes the broker redeliver the message instead."""
        self._guarded(lambda link: link.acknowledge(tag))

    def reject(self, tag: int, *, requeue: bool) -> None:
        """Reject; a lost connection makes the broker redeliver the message instead."""
        self._guarded(lambda link: link.reject(tag, requeue=requeue))

    def reject_later(self, tag: int, delay_s: float) -> None:
        """Requeue after a delay; a lost connection makes the broker redeliver the message instead."""
        self._guarded(lambda link: link.reject_later(tag, delay_s))

    def process_events(self, time_limit_s: float) -> None:
        """Serve the connection; while it is down, wait for the next attempt or make it."""
        if self._closed:
            return
        self._notice_dead_link()
        if self._link is None:
            self._reconnect_or_wait(time_limit_s)
            return
        try:
            self._link.process_events(time_limit_s)
        except AmqpError:
            self._lose()

    def _guarded(self, action: Callable[[AmqpLink], None]) -> None:
        if self._link is None:
            return
        try:
            action(self._link)
        except AmqpError:
            self._lose()

    def _notice_dead_link(self) -> None:
        if self._link is not None and not self._link.is_open:
            self._lose()

    def _reconnect_or_wait(self, time_limit_s: float) -> None:
        remaining_s = (self._next_attempt - self._clock.now()).total_seconds()
        if remaining_s > 0:
            self._pause.wait(min(time_limit_s, remaining_s))
            return
        try:
            link = self._links.connect()
        except (AmqpError, OSError) as error:
            self._logger.debug("broker still unreachable: %r", error)
            self._schedule_next_attempt()
            return
        self._restore(link)

    def _restore(self, link: AmqpLink) -> None:
        self._link = link
        flushed = len(self._buffer)
        try:
            self._flush(link)
            if self._subscription is not None:
                link.subscribe(*self._subscription)
        except (AmqpError, StatusDeliveryError):
            self._lose()
            return
        self._backoff.reset()
        self._down = False
        self._logger.info("broker connection restored", extra={"statuses_sent_late": flushed})

    def _flush(self, link: AmqpLink) -> None:
        while self._buffer:
            try:
                link.publish(*self._buffer[0])
            except StatusDeliveryError as error:
                if not link.is_open:
                    raise
                self._logger.error("buffered message dropped: %s", error)
            self._buffer.popleft()

    def _keep(self, message: _Message) -> None:
        if len(self._buffer) >= self._max_buffered:
            self._buffer.popleft()
            self._logger.warning("message buffer full, oldest message dropped")
        self._buffer.append(message)

    def _lose(self) -> None:
        self._drop_link()
        if not self._down:
            self._down = True
            self._logger.warning("broker connection lost, reconnecting")
        self._schedule_next_attempt()

    def _schedule_next_attempt(self) -> None:
        self._next_attempt = self._clock.now() + timedelta(seconds=self._backoff.next_delay())

    def _drop_link(self) -> None:
        link, self._link = self._link, None
        if link is None:
            return
        try:
            link.close()
        except AmqpError:
            self._logger.debug("closing the lost connection failed", exc_info=True)
