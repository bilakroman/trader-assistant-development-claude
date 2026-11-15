"""REST access to the gateway, validating every response against the contract."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass

import httpx

from acceptance.contracts import ContractKind, ContractValidator, ContractViolationError
from acceptance.jsontypes import JsonObject

REQUEST_TIMEOUT_S = 10.0
CORRELATION_HEADER = "x-correlation-id"
HTTP_ERROR_FLOOR = 400


@dataclass(frozen=True)
class ApiResponse:
    """A REST response that satisfied the contract schema for its status."""

    status_code: int
    content_type: str
    body: JsonObject
    correlation_id: str | None

    @property
    def items(self) -> list[JsonObject]:
        """The candles of a successful list response."""
        items: list[JsonObject] = self.body["items"]
        return items


class CandleApi:
    """Client of GET /api/v1/candles of the gateway, directly or through web."""

    def __init__(self, base_url: str, validator: ContractValidator, source: str) -> None:
        """Talk to base_url; source labels the validation ledger entries."""
        self._base_url = base_url
        self._validator = validator
        self._source = source

    def candles(self, params: Mapping[str, str]) -> ApiResponse:
        """Request candles and validate the response (list for success, problem for errors)."""
        response = httpx.get(
            f"{self._base_url}/api/v1/candles", params=dict(params), timeout=REQUEST_TIMEOUT_S
        )
        try:
            body: JsonObject = json.loads(response.text)
        except ValueError as error:
            raise ContractViolationError(
                f"{self._source}: HTTP {response.status_code} body is not JSON: {response.text[:200]}"
            ) from error
        kind = ContractKind.PROBLEM if response.status_code >= HTTP_ERROR_FLOOR else ContractKind.CANDLE_LIST
        self._validator.validate(kind, body, self._source)
        return ApiResponse(
            response.status_code,
            response.headers.get("content-type", ""),
            body,
            response.headers.get(CORRELATION_HEADER),
        )
