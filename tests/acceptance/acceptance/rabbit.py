"""RabbitMQ: the management API, AMQP as a service account, and the test-only observation queue."""

from __future__ import annotations

import base64
import json
import uuid
from dataclasses import dataclass
from urllib.parse import quote

import httpx
import pika
from pika.exceptions import AMQPError

from acceptance.jsontypes import JsonDocument, JsonObject

VHOST = "trader"
HTTP_TIMEOUT_S = 15.0
COMMANDS_EXCHANGE = "run.commands"
STATUS_EXCHANGE = "run.status"
COMMANDS_KEY = "strategy-execution"
STATUS_KEY = "strategy-management"
COMMAND_QUEUE = "strategy-execution.commands"
STATUS_QUEUE = "strategy-management.status"
DEAD_LETTER_QUEUE = "run.dead-letter"
AMQP_PORT = 5672
AMQP_TIMEOUT_S = 10.0
QUEUE_EXPIRY_MS = 6 * 3600 * 1000
FETCH_BATCH = 200
MALFORMED_COMMAND = "this is not json {"  # published on purpose by NC-I2-06, followed by a random suffix


@dataclass(frozen=True)
class ObservedMessage:
    """One message taken from the test queue."""

    exchange: str
    body: str


class RabbitManagement:
    """HTTP management API with one account."""

    def __init__(self, base_url: str, username: str, password: str) -> None:
        """Talk to base_url as username."""
        self._base_url = base_url
        self._auth = (username, password)

    def status(self, path: str = "/api/overview") -> int:
        """Status of a GET with this account."""
        return httpx.get(f"{self._base_url}{path}", auth=self._auth, timeout=HTTP_TIMEOUT_S).status_code

    def get_json(self, path: str) -> JsonDocument:
        """GET and decode."""
        response = httpx.get(f"{self._base_url}{path}", auth=self._auth, timeout=HTTP_TIMEOUT_S)
        response.raise_for_status()
        return response.json()

    def put(self, path: str, body: JsonObject) -> None:
        """PUT a definition."""
        httpx.put(
            f"{self._base_url}{path}", json=body, auth=self._auth, timeout=HTTP_TIMEOUT_S
        ).raise_for_status()

    def post(self, path: str, body: JsonObject) -> JsonDocument:
        """POST and decode."""
        response = httpx.post(f"{self._base_url}{path}", json=body, auth=self._auth, timeout=HTTP_TIMEOUT_S)
        response.raise_for_status()
        return response.json() if response.content else {}

    def delete(self, path: str) -> None:
        """DELETE; a missing object is not an error."""
        response = httpx.delete(f"{self._base_url}{path}", auth=self._auth, timeout=HTTP_TIMEOUT_S)
        if response.status_code not in (httpx.codes.NO_CONTENT, httpx.codes.NOT_FOUND):
            response.raise_for_status()

    def queue_names(self) -> list[str]:
        """Names of the queues of the vhost."""
        return [str(queue["name"]) for queue in self.get_json(f"/api/queues/{VHOST}")]

    def queue_messages(self, queue: str, count: int = FETCH_BATCH, *, requeue: bool) -> list[JsonObject]:
        """Messages of a queue; requeue keeps them in the queue."""
        reply = self.post(
            f"/api/queues/{VHOST}/{quote(queue, safe='')}/get",
            {
                "count": count,
                "ackmode": "ack_requeue_true" if requeue else "ack_requeue_false",
                "encoding": "auto",
            },
        )
        messages: list[JsonObject] = reply
        return messages

    def publish(self, exchange: str, routing_key: str, payload: str) -> bool:
        """Publish a text payload through the HTTP API; True when it was routed."""
        reply = self.post(
            f"/api/exchanges/{VHOST}/{quote(exchange, safe='')}/publish",
            {
                "properties": {"delivery_mode": 2, "content_type": "application/json"},
                "routing_key": routing_key,
                "payload": payload,
                "payload_encoding": "string",
            },
        )
        return bool(reply["routed"])


class ObservationQueue:
    """The test-only queue bound to both exchanges, owned by a test account; created and removed here."""

    def __init__(self, admin: RabbitManagement, base_url: str, account_password: str) -> None:
        """Prepare names; nothing exists until create()."""
        token = uuid.uuid4().hex[:10]
        self.account = f"acceptance-{token}"
        self.queue = f"acceptance.observe.{token}"
        self._admin = admin
        self._base_url = base_url
        self._password = account_password

    @classmethod
    def restore(
        cls, admin: RabbitManagement, base_url: str, account: str, queue: str, password: str
    ) -> ObservationQueue:
        """Re-attach to the queue and account created earlier."""
        instance = cls(admin, base_url, password)
        instance.account = account
        instance.queue = queue
        return instance

    @property
    def password(self) -> str:
        """The password of the test account (a throwaway)."""
        return self._password

    def create(self) -> None:
        """Create the account, the queue and the two bindings."""
        vhost = quote(VHOST, safe="")
        self._admin.put(f"/api/users/{self.account}", {"password": self._password, "tags": "management"})
        self._admin.put(
            f"/api/permissions/{vhost}/{self.account}",
            {"configure": "^acceptance\\.observe\\..*", "write": "^acceptance\\.observe\\..*", "read": ".*"},
        )
        mine = RabbitManagement(self._base_url, self.account, self._password)
        mine.put(
            f"/api/queues/{vhost}/{quote(self.queue, safe='')}",
            {"durable": True, "auto_delete": False, "arguments": {"x-expires": QUEUE_EXPIRY_MS}},
        )
        for exchange, key in ((COMMANDS_EXCHANGE, COMMANDS_KEY), (STATUS_EXCHANGE, STATUS_KEY)):
            mine.post(
                f"/api/bindings/{vhost}/e/{quote(exchange, safe='')}/q/{quote(self.queue, safe='')}",
                {"routing_key": key},
            )

    def drain(self) -> list[ObservedMessage]:
        """Take every message currently in the queue, as the test account."""
        mine = RabbitManagement(self._base_url, self.account, self._password)
        taken: list[ObservedMessage] = []
        while True:
            batch = mine.queue_messages(self.queue, requeue=False)
            if not batch:
                return taken
            taken.extend(ObservedMessage(str(m["exchange"]), str(m["payload"])) for m in batch)

    def remove(self) -> None:
        """Delete the queue and the account."""
        self._admin.delete(f"/api/queues/{quote(VHOST, safe='')}/{quote(self.queue, safe='')}")
        self._admin.delete(f"/api/users/{self.account}")


class AmqpClient:
    """A plain AMQP connection of one service account."""

    def __init__(self, host: str, username: str, password: str) -> None:
        """Connect to the broker in vhost trader."""
        self._parameters = pika.ConnectionParameters(
            host=host,
            port=AMQP_PORT,
            virtual_host=VHOST,
            credentials=pika.PlainCredentials(username, password),
            socket_timeout=AMQP_TIMEOUT_S,
            blocked_connection_timeout=AMQP_TIMEOUT_S,
        )

    def can_read(self, queue: str) -> bool:
        """Whether basic_get on the queue is allowed; a fetched message is left unacknowledged (requeued)."""
        try:
            connection = pika.BlockingConnection(self._parameters)
        except AMQPError:
            return False
        try:
            channel = connection.channel()
            channel.basic_get(queue=queue, auto_ack=False)
            return True
        except AMQPError:
            return False
        finally:
            if connection.is_open:
                connection.close()

    def publish_raw(self, exchange: str, routing_key: str, payload: bytes) -> None:
        """Publish a persistent message; raises when the broker refuses."""
        connection = pika.BlockingConnection(self._parameters)
        try:
            channel = connection.channel()
            channel.confirm_delivery()
            channel.basic_publish(
                exchange,
                routing_key,
                payload,
                pika.BasicProperties(content_type="application/json", delivery_mode=2),
            )
        finally:
            if connection.is_open:
                connection.close()


def basic_auth_header(username: str, password: str) -> str:
    """The Authorization header value for basic auth."""
    return "Basic " + base64.b64encode(f"{username}:{password}".encode()).decode()


def decode_message(body: str) -> JsonObject:
    """Decode a message body that must be a JSON object."""
    decoded = json.loads(body)
    if not isinstance(decoded, dict):
        raise AssertionError(f"message body is not a JSON object: {body[:100]}")
    return decoded
