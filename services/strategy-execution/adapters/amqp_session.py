"""The AMQP connection of the executor: one consuming channel, one publishing channel with confirms."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

import pika
from pika.exceptions import AMQPError, NackError, UnroutableError
from pika.spec import PERSISTENT_DELIVERY_MODE

from adapters.amqp_clients import AmqpCommandChannel, AmqpLink, AmqpLinkSource, AmqpPublisher, Delivery
from application.errors import StatusDeliveryError

AmqpError = AMQPError
JSON_CONTENT_TYPE = "application/json"
HEARTBEAT_S = 30
CONNECTION_ATTEMPT_TIMEOUT_S = 10.0


class _DeliveryMethod(Protocol):
    delivery_tag: int


class AmqpSession(AmqpPublisher, AmqpCommandChannel):
    """Wraps a pika `BlockingConnection`; all calls must come from one thread."""

    def __init__(self, host: str, port: int, virtual_host: str, username: str, password: str) -> None:
        """Receive the connection data; nothing is opened yet."""
        self._parameters = pika.ConnectionParameters(
            host=host,
            port=port,
            virtual_host=virtual_host,
            credentials=pika.PlainCredentials(username, password),
            heartbeat=HEARTBEAT_S,
            socket_timeout=CONNECTION_ATTEMPT_TIMEOUT_S,
        )
        self._connection: Any = None
        self._consuming: Any = None
        self._publishing: Any = None
        self._consumer_tag: str | None = None

    @property
    def is_open(self) -> bool:
        """Tell whether the connection is usable."""
        return bool(self._connection is not None and self._connection.is_open)

    def open(self) -> None:
        """Connect and open both channels; publisher confirms are on for the publishing one."""
        self._connection = pika.BlockingConnection(self._parameters)
        self._consuming = self._connection.channel()
        self._consuming.basic_qos(prefetch_count=1)
        self._publishing = self._connection.channel()
        self._publishing.confirm_delivery()

    def close(self) -> None:
        """Close the connection; a connection that is already gone is not an error."""
        if self._connection is not None and self._connection.is_open:
            self._connection.close()

    def publish(self, exchange: str, routing_key: str, body: bytes) -> None:
        """Send a persistent JSON message and wait for the broker's confirmation."""
        properties = pika.BasicProperties(
            content_type=JSON_CONTENT_TYPE, delivery_mode=PERSISTENT_DELIVERY_MODE
        )
        try:
            self._publishing.basic_publish(exchange, routing_key, body, properties, mandatory=True)
        except (UnroutableError, NackError) as error:
            raise StatusDeliveryError(f"broker did not accept the message: {error!r}") from error
        except AMQPError as error:
            raise StatusDeliveryError(f"message could not be sent: {error!r}") from error

    def subscribe(self, queue: str, handler: Callable[[Delivery], None]) -> None:
        """Start consuming `queue`; `handler` runs inside `process_events`."""

        def on_message(_channel: object, method: _DeliveryMethod, _properties: object, body: bytes) -> None:
            handler(Delivery(method.delivery_tag, body))

        self._consumer_tag = self._consuming.basic_consume(queue, on_message)

    def unsubscribe(self) -> None:
        """Stop receiving new messages."""
        if self._consumer_tag is not None and self._connection.is_open:
            self._consuming.basic_cancel(self._consumer_tag)
        self._consumer_tag = None

    def acknowledge(self, tag: int) -> None:
        """Acknowledge a processed message."""
        self._consuming.basic_ack(tag)

    def reject(self, tag: int, *, requeue: bool) -> None:
        """Reject a message; without requeue the broker dead-letters it."""
        self._consuming.basic_nack(tag, requeue=requeue)

    def reject_later(self, tag: int, delay_s: float) -> None:
        """Requeue a message after a delay."""
        self._connection.call_later(delay_s, lambda: self._consuming.basic_nack(tag, requeue=True))

    def process_events(self, time_limit_s: float) -> None:
        """Serve the connection for up to the time limit."""
        self._connection.process_data_events(time_limit=time_limit_s)


class AmqpLinkFactory(AmqpLinkSource):
    """Opens a fresh `AmqpSession` for every connection attempt."""

    def __init__(self, host: str, port: int, virtual_host: str, username: str, password: str) -> None:
        """Receive the connection data."""
        self._host = host
        self._port = port
        self._virtual_host = virtual_host
        self._username = username
        self._password = password

    def connect(self) -> AmqpLink:
        """Connect and return the open session."""
        session = AmqpSession(self._host, self._port, self._virtual_host, self._username, self._password)
        session.open()
        return session
