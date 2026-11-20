"""REST adapter of the `CandleHistory` port: `GET /api/v1/candles` of `market-data`."""

from __future__ import annotations

import http.client
import json
import urllib.parse

from adapters.candle_payload_decoder import CandlePayloadDecoder, MalformedMessageError
from application.candle_history import CandleHistory
from application.errors import HistoryUnavailableError, TimeframeNotServedError
from domain.candle import Candle
from domain.timeframe import Timeframe

CANDLES_PATH = "/api/v1/candles"
MAX_LIMIT = 1000
HTTP_OK = 200
HTTP_NOT_FOUND = 404
CORRELATION_HEADER = "X-Correlation-Id"


class MarketDataHistoryClient(CandleHistory):
    """Reads the newest candles of a stream and keeps the closed ones."""

    def __init__(self, base_url: str, correlation_id: str, timeout_s: float) -> None:
        """Receive the internal URL of `market-data`, the id sent with each request and the timeout."""
        parts = urllib.parse.urlsplit(base_url)
        if parts.scheme != "http" or not parts.hostname:
            raise ValueError(f"MARKET_DATA_URL must be an http URL with a host, got {base_url!r}")
        self._host = parts.hostname
        self._port = parts.port or 80
        self._correlation_id = correlation_id
        self._timeout_s = timeout_s
        self._decoder = CandlePayloadDecoder()

    def closed_candles(self, instrument: str, timeframe: Timeframe, limit: int) -> list[Candle]:
        """Return up to `limit` newest closed candles, oldest first."""
        query = urllib.parse.urlencode(
            {"instrument": instrument, "timeframe": timeframe.value, "limit": min(limit, MAX_LIMIT)}
        )
        status, body = self._get(f"{CANDLES_PATH}?{query}")
        if status == HTTP_NOT_FOUND:
            raise TimeframeNotServedError(f"market-data answered 404 for {instrument} {timeframe.value}")
        if status != HTTP_OK:
            raise HistoryUnavailableError(f"market-data answered {status} for {instrument} {timeframe.value}")
        candles = self._decode(body)
        return [candle for candle in candles if candle.is_closed]

    def _get(self, target: str) -> tuple[int, bytes]:
        connection = http.client.HTTPConnection(self._host, self._port, timeout=self._timeout_s)
        try:
            connection.request("GET", target, headers={CORRELATION_HEADER: self._correlation_id})
            response = connection.getresponse()
            return response.status, response.read()
        except (OSError, http.client.HTTPException) as error:
            raise HistoryUnavailableError(f"market-data is not reachable: {error}") from error
        finally:
            connection.close()

    def _decode(self, body: bytes) -> list[Candle]:
        try:
            document = json.loads(body)
            items = document["items"]
            return [self._decoder.decode(item) for item in items]
        except (ValueError, KeyError, TypeError, MalformedMessageError) as error:
            raise HistoryUnavailableError(f"market-data sent an invalid candle list: {error}") from error
