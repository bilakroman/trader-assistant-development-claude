"""REST access to the gateway, validating every response against the contract."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass

import httpx

from acceptance.account import ThrowawayAccount
from acceptance.contracts import ContractKind, ContractValidator, ContractViolationError
from acceptance.jsontypes import JsonObject
from acceptance.restroutes import RestRoutes

REQUEST_TIMEOUT_S = 10.0
CORRELATION_HEADER = "x-correlation-id"
SESSION_COOKIE = "ta_session"
SESSION_PATH = "/api/v1/session"
RUNS_PATH = "/api/v1/runs"
CANDLES_PATH = "/api/v1/candles"


@dataclass(frozen=True)
class ApiResponse:
    """A REST response that satisfied the contract schema for its status."""

    status_code: int
    content_type: str
    body: JsonObject
    correlation_id: str | None
    set_cookie: str = ""

    @property
    def items(self) -> list[JsonObject]:
        """The candles (or events) of a successful list response."""
        items: list[JsonObject] = self.body["items"]
        return items


class GatewayApi:
    """Client of the public REST API (through web or directly), with an optional session cookie."""

    def __init__(
        self, base_url: str, validator: ContractValidator, source: str, cookie: str | None = None
    ) -> None:
        """Talk to base_url; source labels the validation ledger; cookie is a ta_session value."""
        self._base_url = base_url
        self._validator = validator
        self._source = source
        self._cookie = cookie

    @property
    def cookie(self) -> str | None:
        """The session cookie value in use."""
        return self._cookie

    def with_cookie(self, cookie: str | None) -> GatewayApi:
        """The same client with another cookie (None: no session)."""
        return GatewayApi(self._base_url, self._validator, self._source, cookie)

    def login(self, account: ThrowawayAccount, password: str | None = None) -> ApiResponse:
        """POST /api/v1/session; on success the cookie of the client is replaced."""
        body = {"username": account.username, "password": account.password if password is None else password}
        response = self.call("POST", SESSION_PATH, json_body=body)
        if response.status_code == httpx.codes.OK:
            self._cookie = self.cookie_value(response.set_cookie)
        return response

    @staticmethod
    def cookie_value(set_cookie: str) -> str:
        """The ta_session value of a Set-Cookie header."""
        first = set_cookie.split(";", 1)[0]
        name, _, value = first.partition("=")
        if name.strip() != SESSION_COOKIE:
            raise AssertionError(f"no {SESSION_COOKIE} cookie in {set_cookie!r}")
        return value

    def call(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, str] | None = None,
        json_body: JsonObject | None = None,
        raw_body: str | None = None,
    ) -> ApiResponse:
        """Send a request and validate the answer (the schema is chosen by route and status)."""
        cookies = {SESSION_COOKIE: self._cookie} if self._cookie else None
        response = httpx.request(
            method,
            f"{self._base_url}{path}",
            params=dict(params) if params else None,
            json=json_body,
            content=raw_body,
            headers={"content-type": "application/json"} if raw_body is not None else None,
            cookies=cookies,
            timeout=REQUEST_TIMEOUT_S,
        )
        kind = RestRoutes.kind_of(method, path, response.status_code)
        body: JsonObject = {}
        if kind is not None:
            try:
                body = json.loads(response.text)
            except ValueError as error:
                raise ContractViolationError(
                    f"{self._source}: {method} {path} HTTP {response.status_code} body is not JSON: "
                    f"{response.text[:200]}"
                ) from error
            self._validator.validate(kind, body, self._source)
        return ApiResponse(
            response.status_code,
            response.headers.get("content-type", ""),
            body,
            response.headers.get(CORRELATION_HEADER),
            response.headers.get("set-cookie", ""),
        )

    def unvalidated_status(self, method: str, path: str) -> int:
        """Status of a request whose body is not interesting (used for 401 sweeps)."""
        cookies = {SESSION_COOKIE: self._cookie} if self._cookie else None
        return httpx.request(
            method, f"{self._base_url}{path}", cookies=cookies, timeout=REQUEST_TIMEOUT_S
        ).status_code


class CandleApi:
    """GET /api/v1/candles; logs in with the throwaway account on first use unless given a cookie."""

    def __init__(
        self, base_url: str, validator: ContractValidator, source: str, cookie: str | None = None
    ) -> None:
        """Talk to base_url; source labels the validation ledger entries."""
        self._api = GatewayApi(base_url, validator, source, cookie)

    def candles(self, params: Mapping[str, str]) -> ApiResponse:
        """Request candles and validate the response (list for success, problem for errors)."""
        if self._api.cookie is None:
            self._api.login(ThrowawayAccount.from_environment())
        return self._api.call("GET", CANDLES_PATH, params=params)
