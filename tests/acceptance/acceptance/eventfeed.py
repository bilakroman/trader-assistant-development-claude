"""The strategy-outcomes set plays strategy-execution on strategy.events.v1 and reads what was stored."""

from __future__ import annotations

import json

from acceptance.contracts import ContractKind, ContractValidator
from acceptance.jsontypes import JsonObject
from acceptance.kafka import KafkaPublisher
from acceptance.polling import Poller
from acceptance.rest import GatewayApi

EVENTS_TOPIC = "strategy.events.v1"
EVENTS_PATH = "/api/v1/runs/{run_id}/events"
HTTP_OK = 200
POLL_INTERVAL_S = 1.0


class ExecutorPlayer:
    """Publishes strategy events as strategy-execution does: validated messages, key run_id, its account."""

    def __init__(self, publisher: KafkaPublisher, validator: ContractValidator) -> None:
        """Publish through publisher; every message is validated first (test messages obey the contract)."""
        self._publisher = publisher
        self._validator = validator

    def publish(self, message: JsonObject) -> int:
        """Publish one message of strategy.events.v1 and return its offset."""
        self._validator.validate(ContractKind.STRATEGY_EVENT_MESSAGE, message, f"kafka-out:{EVENTS_TOPIC}")
        payload: JsonObject = message["payload"]
        value = json.dumps(message).encode("utf-8")
        return self._publisher.publish(EVENTS_TOPIC, str(payload["run_id"]), value).offset


class StoredEventReader:
    """GET /api/v1/runs/{run_id}/events of strategy-outcomes, page by page (every page validated)."""

    def __init__(self, api: GatewayApi, page_limit: int) -> None:
        """Read through api with pages of page_limit events."""
        self._api = api
        self._page_limit = page_limit

    def events(self, run_id: str) -> list[JsonObject]:
        """Every stored event of the run, following next_after_sequence until it is null."""
        collected: list[JsonObject] = []
        after = 0
        while True:
            page = self._api.call(
                "GET",
                EVENTS_PATH.format(run_id=run_id),
                params={"after_sequence": str(after), "limit": str(self._page_limit)},
            )
            assert page.status_code == HTTP_OK, f"events of {run_id} answered {page.status_code}: {page.body}"
            items: list[JsonObject] = page.body["items"]
            assert len(items) <= self._page_limit, (
                f"a page has {len(items)} events, the limit was {self._page_limit}"
            )
            collected.extend(items)
            if page.body["next_after_sequence"] is None:
                return collected
            after = int(page.body["next_after_sequence"])

    def at_least(self, run_id: str, count: int, timeout_s: float, description: str) -> list[JsonObject]:
        """Poll until the run has at least count stored events; return them."""
        return Poller(POLL_INTERVAL_S).until(
            lambda: found if len(found := self.events(run_id)) >= count else None, timeout_s, description
        )
