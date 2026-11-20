"""A stand-in for `market-data`: the REST history on a loopback port and a scripted candle stream in Kafka."""

from __future__ import annotations

import http.server
import json
import threading
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from confluent_kafka import Producer

from tests.integration.broker_access import CANDLES_TOPIC, kafka_config
from tests.support import ContractSchemas

SCHEMAS = ContractSchemas()
TIMEFRAME_STEP = {"M5": timedelta(minutes=5), "H1": timedelta(hours=1)}
BASE_TIME = datetime(2025, 1, 2, 9, 0, tzinfo=UTC)
PRICE_UNIT = Decimal("0.00010")
FLUSH_TIMEOUT_S = 30.0
HTTP_NOT_FOUND = 404


def timestamp(value: datetime) -> str:
    """Format a market time as the contracts want it."""
    return value.astimezone(UTC).replace(tzinfo=None).isoformat(timespec="seconds") + "Z"


class CandleFactory:
    """Builds the payload objects of candles of one instrument; sequences increase per timeframe key."""

    def __init__(self, instrument: str) -> None:
        self.instrument = instrument
        self._sequences: dict[str, int] = {}

    def candle(
        self,
        timeframe: str,
        index: int,
        *,
        open_: str | None = None,
        close: str | None = None,
        high: str = "1.20000",
        low: str = "1.00000",
        closed: bool = True,
    ) -> dict[str, Any]:
        """The `index`-th candle of the timeframe from 2025-01-02T09:00Z; by default the close rises by 1 pip per M5 step."""
        self._sequences[timeframe] = self._sequences.get(timeframe, 0) + 1
        default_close = Decimal("1.08000") + PRICE_UNIT * index
        return {
            "instrument": self.instrument,
            "timeframe": timeframe,
            "open_time": timestamp(BASE_TIME + TIMEFRAME_STEP[timeframe] * index),
            "open": open_ if open_ is not None else format(default_close, "f"),
            "high": high,
            "low": low,
            "close": close if close is not None else format(default_close, "f"),
            "is_closed": closed,
            "source": "histdata",
            "sequence": self._sequences[timeframe],
        }


class StubMarketData:
    """Serves `GET /api/v1/candles` from scripted histories; can hold the answer back to let the test publish first."""

    def __init__(self) -> None:
        self.histories: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self.requests: list[str] = []
        self.request_seen = threading.Event()
        self.release = threading.Event()
        self.release.set()
        histories, requests, seen, release = self.histories, self.requests, self.request_seen, self.release

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                query = dict(part.split("=") for part in self.path.partition("?")[2].split("&"))
                requests.append(f"{query['timeframe']}:{query['limit']}")
                seen.set()
                release.wait(60.0)
                items = histories.get((query["instrument"], query["timeframe"]))
                if items is None:
                    self._answer(HTTP_NOT_FOUND, {"code": "NOT_FOUND", "message": "not served"})
                    return
                self._answer(200, {"items": items[-int(query["limit"]) :]})

            def _answer(self, status: int, body: dict[str, Any]) -> None:
                raw = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, format: str, *args: object) -> None:
                return

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def url(self) -> str:
        """Base URL for `MARKET_DATA_URL`."""
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def hold_answers(self) -> None:
        """Make the next requests wait until `release` is set."""
        self.release.clear()

    def close(self) -> None:
        """Stop the server."""
        self.release.set()
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(5.0)


class CandleStream:
    """Publishes candle messages to `market.candles.v1` as the `market-data` account."""

    def __init__(self) -> None:
        self._producer = Producer(
            {
                **kafka_config("market-data", "kafka_market_data_password"),
                "acks": "all",
                "enable.idempotence": True,
                "compression.type": "none",
            }
        )

    def publish(self, payload: dict[str, Any], message_type: str = "candle.closed") -> None:
        """Validate the message against the contract and send it, keyed `<instrument>:<timeframe>`."""
        message = {
            "message_id": str(uuid.uuid4()),
            "type": message_type,
            "schema_version": 1,
            "produced_at": datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "producer": "market-data",
            "payload": payload,
        }
        assert SCHEMAS.errors("candle-message.schema.json", message) == [], message
        key = f"{payload['instrument']}:{payload['timeframe']}"
        self._producer.produce(CANDLES_TOPIC, key=key.encode(), value=json.dumps(message).encode())
        assert self._producer.flush(FLUSH_TIMEOUT_S) == 0, "candle message was not acknowledged"
