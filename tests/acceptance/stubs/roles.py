"""The roles of the stub: which operations of its contract a stub answers and from which scenario data."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Protocol

from acceptance.jsontypes import JsonObject
from acceptance.oracle import parse_utc
from stubs.books import CandleBook, EventBook, RunBook, RunConflictError, SessionBook, UnknownRunError

JSON_CONTENT = "application/json"
PROBLEM_CONTENT = "application/problem+json"
TEXT_CONTENT = "text/plain"
HEALTHY: JsonObject = {"status": "ok"}
PUBLIC_DEFAULT_LIMIT = 300
INTERNAL_DEFAULT_LIMIT = 1000
EVENTS_DEFAULT_LIMIT = 500
SESSION_COOKIE = "ta_session"
PROBLEM_TITLES = {
    "VALIDATION_FAILED": "Validation failed",
    "UNAUTHORIZED": "Unauthorized",
    "NOT_FOUND": "Not found",
    "CONFLICT": "Conflict",
    "INTERNAL_ERROR": "Internal error",
}


@dataclass(frozen=True)
class StubCall:
    """A request that satisfied the contract, with its parameters converted to their schema types."""

    operation_id: str
    path_values: Mapping[str, str]
    query: Mapping[str, object]
    body: JsonObject | None
    session_token: str | None
    correlation_id: str


@dataclass(frozen=True)
class StubAnswer:
    """What the stub sends back."""

    status: int
    body: object
    content_type: str = JSON_CONTENT
    headers: Mapping[str, str] = field(default_factory=dict)

    @classmethod
    def problem(cls, status: int, code: str, detail: str, correlation_id: str) -> StubAnswer:
        """An error answer of error.schema.json."""
        return cls(
            status,
            {
                "type": "about:blank",
                "title": PROBLEM_TITLES.get(code, code),
                "status": status,
                "detail": detail,
                "code": code,
                "retryable": False,
                "correlation_id": correlation_id,
            },
            PROBLEM_CONTENT,
        )


class StubRole(Protocol):
    """One replaced service."""

    @property
    def name(self) -> str:
        """The role name, also the stem of its OpenAPI document."""
        ...

    @property
    def serves_websocket(self) -> bool:
        """Whether /ws belongs to the role."""
        ...

    def answer(self, call: StubCall) -> StubAnswer:
        """The answer to a request that satisfied the contract."""
        ...

    def control(self, action: str, target: str, body: JsonObject) -> StubAnswer:
        """A change of the scenario ordered by a test (POST /_stub/<action>/<target>)."""
        ...


Handler = Callable[[StubCall], StubAnswer]


class HandlerTable:
    """operationId -> handler, with the operations every role has (health, metrics)."""

    def __init__(self, handlers: Mapping[str, Handler]) -> None:
        """Use the role's handlers plus the common ones."""
        common: dict[str, Handler] = {
            "live": lambda call: StubAnswer(200, HEALTHY),
            "ready": lambda call: StubAnswer(200, HEALTHY),
            "metrics": lambda call: StubAnswer(200, "", TEXT_CONTENT),
        }
        self._handlers = {**common, **handlers}

    def answer(self, call: StubCall) -> StubAnswer:
        """Dispatch; an operation without a handler is answered 500 (a gap of the stub, never a success)."""
        handler = self._handlers.get(call.operation_id)
        if handler is None:
            return StubAnswer.problem(
                500, "INTERNAL_ERROR", f"stub has no {call.operation_id}", call.correlation_id
            )
        return handler(call)


class CandleService:
    """Candle and source answers shared by the market-data and gateway roles."""

    def __init__(self, candles: CandleBook) -> None:
        """Answer from candles."""
        self._candles = candles

    def list_candles(self, call: StubCall) -> StubAnswer:
        """GET /api/v1/candles: newest `limit` candles of the range; unserved instrument or timeframe 404."""
        instrument, timeframe = str(call.query["instrument"]), str(call.query["timeframe"])
        if not self._candles.serves(instrument, timeframe):
            return StubAnswer.problem(
                404, "NOT_FOUND", f"{instrument} {timeframe} is not served", call.correlation_id
            )
        items = self._candles.latest(
            timeframe,
            self._text(call.query.get("from")),
            self._text(call.query.get("to")),
            int(str(call.query.get("limit", PUBLIC_DEFAULT_LIMIT))),
        )
        return StubAnswer(200, {"items": items})

    def imported_candles(self, call: StubCall) -> StubAnswer:
        """GET /internal/v1/imported-candles: oldest `limit` candles of the range."""
        instrument, timeframe = str(call.query["instrument"]), str(call.query["timeframe"])
        if not self._candles.serves(instrument, timeframe):
            return StubAnswer.problem(
                404, "NOT_FOUND", f"{instrument} {timeframe} is not imported", call.correlation_id
            )
        items = self._candles.oldest(
            timeframe,
            str(call.query["from"]),
            str(call.query["to"]),
            int(str(call.query.get("limit", INTERNAL_DEFAULT_LIMIT))),
        )
        return StubAnswer(200, {"items": items})

    def source(self, call: StubCall) -> StubAnswer:
        """GET /api/v1/source."""
        return StubAnswer(200, self._candles.source())

    @staticmethod
    def _text(value: object) -> str | None:
        return None if value is None else str(value)


class RunService:
    """Run answers shared by the strategy-management and gateway roles."""

    def __init__(self, runs: RunBook) -> None:
        """Answer from runs."""
        self._runs = runs

    def start(self, call: StubCall) -> StubAnswer:
        """POST /api/v1/runs."""
        instrument = str((call.body or {})["instrument"])
        if not self._runs.serves(instrument):
            return StubAnswer.problem(404, "NOT_FOUND", f"{instrument} is not served", call.correlation_id)
        try:
            return StubAnswer(202, self._runs.start())
        except RunConflictError as error:
            return StubAnswer.problem(409, "CONFLICT", f"run {error} is active", call.correlation_id)

    def latest(self, call: StubCall) -> StubAnswer:
        """GET /api/v1/runs/latest."""
        return StubAnswer(200, {"run": self._runs.latest()})

    def get(self, call: StubCall) -> StubAnswer:
        """GET /api/v1/runs/{run_id}."""
        return self._known(call, lambda run_id: StubAnswer(200, self._runs.get(run_id)))

    def stop(self, call: StubCall) -> StubAnswer:
        """POST /api/v1/runs/{run_id}/stop."""
        return self._known(call, lambda run_id: StubAnswer(202, self._runs.stop(run_id)))

    def set_state(self, run_id: str, body: JsonObject) -> StubAnswer:
        """Control: the state a test orders for a run."""
        reason = body.get("state_reason")
        return StubAnswer(
            200, self._runs.set_state(run_id, str(body["state"]), None if reason is None else str(reason))
        )

    def _known(self, call: StubCall, action: Callable[[str], StubAnswer]) -> StubAnswer:
        run_id = call.path_values["run_id"]
        try:
            return action(run_id)
        except UnknownRunError:
            return StubAnswer.problem(404, "NOT_FOUND", f"run {run_id} is unknown", call.correlation_id)


class EventService:
    """Event answers shared by the strategy-outcomes and gateway roles."""

    def __init__(self, events: EventBook) -> None:
        """Answer from events."""
        self._events = events

    def list_events(self, call: StubCall) -> StubAnswer:
        """GET /api/v1/runs/{run_id}/events."""
        page = self._events.page(
            call.path_values["run_id"],
            int(str(call.query.get("after_sequence", 0))),
            int(str(call.query.get("limit", EVENTS_DEFAULT_LIMIT))),
        )
        return StubAnswer(200, page)

    def store(self, run_id: str, body: JsonObject) -> StubAnswer:
        """Control: store the oracle's events of a demo strategy for run_id."""
        return StubAnswer(200, {"stored": self._events.store_oracle_run(run_id, str(body["strategy_id"]))})


class ControlTable:
    """Control actions of a role: action -> handler(target, body)."""

    def __init__(self, actions: Mapping[str, Callable[[str, JsonObject], StubAnswer]]) -> None:
        """Use actions."""
        self._actions = dict(actions)

    def run(self, action: str, target: str, body: JsonObject) -> StubAnswer:
        """Perform an action; an unknown one is answered 404."""
        handler = self._actions.get(action)
        if handler is None:
            return StubAnswer.problem(404, "NOT_FOUND", f"no control action {action}", str(uuid.uuid4()))
        return handler(target, body)


class MarketDataRole:
    """market-data: candles, source state, imported candles."""

    name = "market-data"
    serves_websocket = False

    def __init__(self, candles: CandleBook) -> None:
        """Answer from candles."""
        service = CandleService(candles)
        self._candles = candles
        self._table = HandlerTable(
            {
                "listCandles": service.list_candles,
                "getSource": service.source,
                "listImportedCandles": service.imported_candles,
            }
        )
        self._control = ControlTable({"replay": self._replay, "timeframes": self._serve_only})

    def answer(self, call: StubCall) -> StubAnswer:
        """Dispatch by operation."""
        return self._table.answer(call)

    def control(self, action: str, target: str, body: JsonObject) -> StubAnswer:
        """replay/<instrument> {"state", "cursor_time"?}; timeframes/<instrument> {"timeframes": [...]}."""
        if target != self._candles.instrument:
            return StubAnswer.problem(404, "NOT_FOUND", f"{target} is not served", str(uuid.uuid4()))
        return self._control.run(action, target, body)

    def _replay(self, target: str, body: JsonObject) -> StubAnswer:
        cursor = body.get("cursor_time")
        try:
            self._candles.replay_at(str(body["state"]), None if cursor is None else parse_utc(str(cursor)))
        except (KeyError, ValueError) as error:
            return StubAnswer.problem(400, "VALIDATION_FAILED", str(error), str(uuid.uuid4()))
        return StubAnswer(200, self._candles.source())

    def _serve_only(self, target: str, body: JsonObject) -> StubAnswer:
        try:
            self._candles.serve_only(frozenset(str(timeframe) for timeframe in body["timeframes"]))
        except (KeyError, TypeError, ValueError) as error:
            return StubAnswer.problem(400, "VALIDATION_FAILED", str(error), str(uuid.uuid4()))
        return StubAnswer(200, {"timeframes": sorted(str(timeframe) for timeframe in body["timeframes"])})


class StrategyManagementRole:
    """strategy-management: runs."""

    name = "strategy-management"
    serves_websocket = False

    def __init__(self, runs: RunBook) -> None:
        """Answer from runs."""
        service = RunService(runs)
        self._table = HandlerTable(
            {
                "startRun": service.start,
                "getLatestRun": service.latest,
                "getRun": service.get,
                "stopRun": service.stop,
            }
        )
        self._control = ControlTable({"run-state": service.set_state})

    def answer(self, call: StubCall) -> StubAnswer:
        """Dispatch by operation."""
        return self._table.answer(call)

    def control(self, action: str, target: str, body: JsonObject) -> StubAnswer:
        """run-state/<run_id> {"state", "state_reason"}."""
        return self._control.run(action, target, body)


class StrategyOutcomesRole:
    """strategy-outcomes: stored events."""

    name = "strategy-outcomes"
    serves_websocket = False

    def __init__(self, events: EventBook) -> None:
        """Answer from events."""
        service = EventService(events)
        self._table = HandlerTable({"listRunEvents": service.list_events})
        self._control = ControlTable({"run-events": service.store})

    def answer(self, call: StubCall) -> StubAnswer:
        """Dispatch by operation."""
        return self._table.answer(call)

    def control(self, action: str, target: str, body: JsonObject) -> StubAnswer:
        """run-events/<run_id> {"strategy_id"}."""
        return self._control.run(action, target, body)


class GatewayRole:
    """gateway: sessions, candles, source, runs and events for web; /ws is served by the server."""

    name = "gateway"
    serves_websocket = True

    def __init__(self, sessions: SessionBook, candles: CandleBook, runs: RunBook, events: EventBook) -> None:
        """Answer from the books."""
        self._sessions = sessions
        candle_service, run_service, event_service = (
            CandleService(candles),
            RunService(runs),
            EventService(events),
        )
        protected: dict[str, Handler] = {
            "listCandles": candle_service.list_candles,
            "getMarketSource": candle_service.source,
            "getSession": self._session,
            "startRun": run_service.start,
            "getLatestRun": run_service.latest,
            "getRun": run_service.get,
            "stopRun": run_service.stop,
            "listRunEvents": event_service.list_events,
        }
        self._table = HandlerTable(
            {
                **{operation: self._with_session(handler) for operation, handler in protected.items()},
                "login": self._login,
                "logout": self._logout,
            }
        )
        self._control = ControlTable({"run-state": run_service.set_state, "run-events": event_service.store})

    def answer(self, call: StubCall) -> StubAnswer:
        """Dispatch by operation."""
        return self._table.answer(call)

    def control(self, action: str, target: str, body: JsonObject) -> StubAnswer:
        """run-state/<run_id>, run-events/<run_id>."""
        return self._control.run(action, target, body)

    def has_session(self, token: str | None) -> bool:
        """Whether a WebSocket handshake with this cookie value may open."""
        return self._sessions.username(token) is not None

    def _with_session(self, handler: Handler) -> Handler:
        def guarded(call: StubCall) -> StubAnswer:
            if self._sessions.username(call.session_token) is None:
                return StubAnswer.problem(401, "UNAUTHORIZED", "no session", call.correlation_id)
            return handler(call)

        return guarded

    def _login(self, call: StubCall) -> StubAnswer:
        body = call.body or {}
        token = self._sessions.login(str(body["username"]), str(body["password"]))
        if token is None:
            return StubAnswer.problem(401, "UNAUTHORIZED", "invalid credentials", call.correlation_id)
        cookie = f"{SESSION_COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/"
        session = {
            "username": str(body["username"]),
            "idle_timeout_seconds": self._sessions.idle_timeout_seconds,
        }
        return StubAnswer(200, session, headers={"Set-Cookie": cookie})

    def _session(self, call: StubCall) -> StubAnswer:
        username = self._sessions.username(call.session_token) or ""
        return StubAnswer(
            200, {"username": username, "idle_timeout_seconds": self._sessions.idle_timeout_seconds}
        )

    def _logout(self, call: StubCall) -> StubAnswer:
        self._sessions.logout(call.session_token)
        cookie = f"{SESSION_COOKIE}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0"
        return StubAnswer(204, None, headers={"Set-Cookie": cookie})
