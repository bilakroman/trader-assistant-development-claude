"""Reads one `CandleList` answer of `market-data`."""

from __future__ import annotations

import json
from collections.abc import Mapping

from adapters.candle_payload_decoder import CandlePayloadDecoder, MalformedMessageError
from adapters.market_data_http import MarketDataHttp
from application.errors import HistoryUnavailableError, TimeframeNotServedError
from domain.candle import Candle

HTTP_OK = 200
HTTP_NOT_FOUND = 404


class CandleListReader:
    """Asks a candle endpoint and decodes its items.

    404 is `TimeframeNotServedError`, any other failure `HistoryUnavailableError`.
    """

    def __init__(self, http: MarketDataHttp) -> None:
        """Receive the HTTP access to `market-data`."""
        self._http = http
        self._decoder = CandlePayloadDecoder()

    def read(self, path: str, query: Mapping[str, str | int]) -> list[Candle]:
        """Return the candles of one answer in the order of the answer."""
        subject = f"{query.get('instrument')} {query.get('timeframe')}"
        answer = self._http.get(path, query)
        if answer.status == HTTP_NOT_FOUND:
            raise TimeframeNotServedError(f"market-data answered 404 for {subject}")
        if answer.status != HTTP_OK:
            raise HistoryUnavailableError(f"market-data answered {answer.status} for {subject}")
        try:
            items = json.loads(answer.body)["items"]
            return [self._decoder.decode(item) for item in items]
        except (ValueError, KeyError, TypeError, MalformedMessageError) as error:
            raise HistoryUnavailableError(f"market-data sent an invalid candle list: {error}") from error
