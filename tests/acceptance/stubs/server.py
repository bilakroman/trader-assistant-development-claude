"""The HTTP and WebSocket server of a stub (aiohttp): contract validation around the role, recording, control.

Every request is validated against the role's OpenAPI document before the role sees it; a request that breaks
the contract is recorded with its violations and answered with an error (400, or 404 for an operation the
contract does not have), never with success. Every answer and every WebSocket frame the stub sends is
validated as well; an answer that would break the contract is a defect of the stub and is replaced by a 500.
Control endpoints under /_stub/ are not part of any contract: the checks read the recorded requests there and
change the scenario.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import time
import uuid
from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass, field

from aiohttp import WSMsgType, web

from acceptance.jsontypes import JsonObject
from stubs.openapi import ContractDocument, Operation, RequestFacts
from stubs.recorder import RecordedRequest, RequestRecorder
from stubs.roles import PROBLEM_CONTENT, SESSION_COOKIE, GatewayRole, StubAnswer, StubCall, StubRole

CORRELATION_HEADER = "X-Correlation-Id"
CONTROL_PREFIX = "/_stub"
WS_MESSAGE_SCHEMA = "https://trader-assistant.local/contracts/v1/ws-message.schema.json"
CLIENT_FRAME: JsonObject = {"$ref": f"{WS_MESSAGE_SCHEMA}#/$defs/client_message"}
SERVER_FRAME: JsonObject = {"$ref": f"{WS_MESSAGE_SCHEMA}#/$defs/server_message"}
ERROR_SCHEMA: JsonObject = {"$ref": "https://trader-assistant.local/contracts/v1/error.schema.json"}
FEED_TICK_S = 0.02
SESSION_ENDED_CLOSE = 4401
REST = "rest"
WS_HANDSHAKE = "ws-handshake"
WS_FRAME = "ws-frame"


@dataclass
class WsConnection:
    """An open /ws connection and its subscriptions."""

    socket: web.WebSocketResponse
    session: str | None = None
    subscriptions: list[JsonObject] = field(default_factory=list)

    def wants(self, frame: JsonObject) -> bool:
        """Whether a data frame matches one of the subscriptions (ws-protocol.md, "Subscription")."""
        kind = frame.get("type")
        payload: JsonObject = frame.get("payload", {})
        for subscription in self.subscriptions:
            channel = subscription.get("channel")
            if kind == "run" and channel == "runs":
                return True
            if kind == "candle" and channel == "candles" and self._same_key(subscription, payload):
                return True
            details: JsonObject = payload.get("details", {})
            if (
                kind == "strategy_event"
                and channel == "strategy_events"
                and subscription.get("instrument") == details.get("instrument")
            ):
                return True
        return False

    @staticmethod
    def _same_key(subscription: JsonObject, values: JsonObject) -> bool:
        return bool(
            subscription.get("instrument") == values.get("instrument")
            and subscription.get("timeframe") == values.get("timeframe")
        )


class StubServer:
    """One stub: a role behind contract validation."""

    def __init__(self, role: StubRole, contract: ContractDocument, recorder: RequestRecorder) -> None:
        """Serve role with contract; record into recorder."""
        self._role = role
        self._contract = contract
        self._recorder = recorder
        self._connections: list[WsConnection] = []

    def application(self) -> web.Application:
        """The aiohttp application: control endpoints, /ws for the gateway role, then every contract path."""
        application = web.Application()
        application.router.add_get(f"{CONTROL_PREFIX}/requests", self._requests)
        application.router.add_get(f"{CONTROL_PREFIX}/violations", self._violations)
        application.router.add_post(f"{CONTROL_PREFIX}/ws-send", self._ws_send)
        application.router.add_post(f"{CONTROL_PREFIX}/ws-close", self._ws_close)
        application.router.add_post(CONTROL_PREFIX + "/{action}/{target}", self._control)
        if self._role.serves_websocket:
            application.router.add_get("/ws", self._websocket)
        if isinstance(self._role, GatewayRole):
            application.cleanup_ctx.append(self._feed_ticker)
        application.router.add_route("*", "/{tail:.*}", self._rest)
        return application

    async def _rest(self, request: web.Request) -> web.StreamResponse:
        correlation_id = self._correlation_id(request)
        facts = RequestFacts(
            request.method,
            request.path,
            {key: request.query.getall(key) for key in request.query},
            await request.read(),
            request.headers.get("Content-Type", ""),
        )
        found = self._contract.find(request.method, request.path)
        if found is None:
            violation = (
                f"{request.method} {request.path} is not an operation of the {self._role.name} contract"
            )
            answer = StubAnswer.problem(404, "NOT_FOUND", violation, correlation_id)
            return self._send(facts, "", answer, [violation], correlation_id)
        operation, values = found
        violations = self._contract.request_violations(operation, values, facts)
        if violations:
            answer = StubAnswer.problem(400, "VALIDATION_FAILED", "; ".join(violations), correlation_id)
            return self._send(facts, operation.operation_id, answer, violations, correlation_id)
        answer = self._role.answer(self._call(operation, values, facts, request, correlation_id))
        defects = self._contract.answer_violations(
            operation, answer.status, answer.content_type, self._contract_view(answer.body)
        )
        if defects:
            stub_defects = [f"stub answer breaks the contract: {defect}" for defect in defects]
            answer = StubAnswer.problem(500, "INTERNAL_ERROR", "; ".join(stub_defects), correlation_id)
            return self._send(facts, operation.operation_id, answer, stub_defects, correlation_id)
        response = self._send(facts, operation.operation_id, answer, [], correlation_id)
        await self._deliver(answer)
        return response

    def _send(
        self,
        facts: RequestFacts,
        operation: str,
        answer: StubAnswer,
        violations: list[str],
        correlation_id: str,
    ) -> web.Response:
        if answer.content_type == PROBLEM_CONTENT:
            violations = violations + [
                f"stub problem body breaks the contract: {error}"
                for error in self._contract.schemas.errors(ERROR_SCHEMA, answer.body)
            ]
        self._recorder.record(
            kind=REST,
            method=facts.method,
            path=facts.path,
            query=facts.query,
            operation=operation,
            status=answer.status,
            violations=violations,
            body=self._decoded(facts.body),
        )
        headers = {CORRELATION_HEADER: correlation_id, **answer.headers}
        if answer.body is None:
            return web.Response(status=answer.status, headers=headers)
        text = answer.body if isinstance(answer.body, str) else json.dumps(answer.body)
        return web.Response(
            status=answer.status, text=text, content_type=answer.content_type, headers=headers
        )

    async def _websocket(self, request: web.Request) -> web.StreamResponse:
        correlation_id = self._correlation_id(request)
        role = self._role
        if not isinstance(role, GatewayRole) or not role.has_session(request.cookies.get(SESSION_COOKIE)):
            answer = StubAnswer.problem(401, "UNAUTHORIZED", "no session", correlation_id)
            self._record_ws(WS_HANDSHAKE, 401, [], None)
            return web.Response(
                status=401,
                text=json.dumps(answer.body),
                content_type=PROBLEM_CONTENT,
                headers={CORRELATION_HEADER: correlation_id},
            )
        socket = web.WebSocketResponse()
        await socket.prepare(request)
        self._record_ws(WS_HANDSHAKE, 101, [], None)
        connection = WsConnection(socket, request.cookies.get(SESSION_COOKIE))
        self._connections.append(connection)
        try:
            async for message in socket:
                if message.type == WSMsgType.TEXT:
                    await self._client_frame(connection, message.data)
        finally:
            self._connections.remove(connection)
        return socket

    async def _client_frame(self, connection: WsConnection, text: str) -> None:
        try:
            frame = json.loads(text)
        except ValueError as error:
            frame, violations = text, [f"frame is not JSON: {error}"]
        else:
            violations = self._contract.schemas.errors(CLIENT_FRAME, frame)
        self._record_ws(WS_FRAME, 0, violations, frame)
        if violations:
            await self._send_frame(
                connection, {"type": "error", "code": "VALIDATION_FAILED", "message": "; ".join(violations)}
            )
            return
        subscription: JsonObject = frame["subscription"]
        if frame["action"] == "subscribe":
            connection.subscriptions.append(subscription)
            await self._send_frame(connection, {"type": "subscribed", "subscription": subscription})
            return
        if subscription in connection.subscriptions:
            connection.subscriptions.remove(subscription)
        await self._send_frame(connection, {"type": "unsubscribed", "subscription": subscription})

    def _contract_view(self, body: object) -> object:
        """What of a body the contract judges: everything but timeframes a check declared as unknown."""
        if isinstance(self._role, GatewayRole):
            return self._role.tolerated.without(body)
        return body

    async def _send_frame(self, connection: WsConnection, frame: JsonObject) -> None:
        defects = self._contract.schemas.errors(SERVER_FRAME, frame)
        if defects:
            raise ValueError(f"stub frame breaks the contract: {defects}")
        await connection.socket.send_str(json.dumps(frame))

    async def _ws_send(self, request: web.Request) -> web.StreamResponse:
        frame: JsonObject = await request.json()
        defects = self._contract.schemas.errors(SERVER_FRAME, frame)
        if defects:
            return web.json_response(
                {"error": "frame breaks the contract", "violations": defects}, status=400
            )
        receivers = [connection for connection in list(self._connections) if connection.wants(frame)]
        for connection in receivers:
            await connection.socket.send_str(json.dumps(frame))
        return web.json_response({"delivered": len(receivers)})

    async def _ws_close(self, request: web.Request) -> web.StreamResponse:
        """Close every open connection with the given code (1013: buffer overflow, 1001: going away)."""
        body: JsonObject = await request.json()
        code = int(body["code"])
        connections = list(self._connections)
        for connection in connections:
            await connection.socket.close(code=code)
        return web.json_response({"closed": len(connections)})

    async def _deliver(self, answer: StubAnswer) -> None:
        """Send the frames of an answer to their subscribers; close the sockets of an ended session."""
        await self._broadcast(answer.frames)
        if answer.ended_session is not None:
            for connection in list(self._connections):
                if connection.session == answer.ended_session:
                    await connection.socket.close(code=SESSION_ENDED_CLOSE)

    async def _broadcast(self, frames: Sequence[JsonObject]) -> None:
        for frame in frames:
            receivers = [connection for connection in list(self._connections) if connection.wants(frame)]
            if not receivers:
                continue
            defects = self._contract.schemas.errors(SERVER_FRAME, self._contract_view(frame))
            if defects:
                raise ValueError(f"stub frame breaks the contract: {defects}")
            text = json.dumps(frame)
            for connection in receivers:
                if not connection.socket.closed:
                    with contextlib.suppress(ConnectionResetError):
                        await connection.socket.send_str(text)

    async def _feed_ticker(self, application: web.Application) -> AsyncIterator[None]:
        """Publish what the scenario's feed releases, while the server runs."""
        task = asyncio.create_task(self._tick_forever())
        yield
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    async def _tick_forever(self) -> None:
        role = self._role
        if not isinstance(role, GatewayRole):
            return
        while True:
            await self._broadcast(role.due_frames(time.monotonic()))
            await asyncio.sleep(FEED_TICK_S)

    async def _requests(self, request: web.Request) -> web.StreamResponse:
        since = int(request.query.get("since", "0"))
        return web.json_response({"requests": [entry.as_json() for entry in self._recorder.since(since)]})

    async def _violations(self, request: web.Request) -> web.StreamResponse:
        since = int(request.query.get("since", "0"))
        found = self._recorder.violations_since(since)
        return web.json_response({"violations": [entry.as_json() for entry in found]})

    async def _control(self, request: web.Request) -> web.StreamResponse:
        body: JsonObject = await request.json() if request.can_read_body else {}
        answer = self._role.control(request.match_info["action"], request.match_info["target"], body)
        await self._deliver(answer)
        return web.json_response(answer.body, status=answer.status)

    def _record_ws(self, kind: str, status: int, violations: list[str], body: object) -> RecordedRequest:
        return self._recorder.record(
            kind=kind,
            method="GET",
            path="/ws",
            query={},
            operation="ws",
            status=status,
            violations=violations,
            body=body,
        )

    def _call(
        self,
        operation: Operation,
        values: Mapping[str, str],
        facts: RequestFacts,
        request: web.Request,
        correlation_id: str,
    ) -> StubCall:
        query = {
            parameter.name: parameter.coerce(facts.query[parameter.name][-1])
            for parameter in operation.parameters
            if parameter.location == "query" and parameter.name in facts.query
        }
        body = json.loads(facts.body.decode("utf-8")) if operation.body_schema is not None else None
        return StubCall(
            operation.operation_id,
            dict(values),
            query,
            body,
            request.cookies.get(SESSION_COOKIE),
            correlation_id,
        )

    @staticmethod
    def _correlation_id(request: web.Request) -> str:
        """The caller's correlation id when it is a UUID, else a new one (contracts/README.md, rule 6)."""
        given = request.headers.get(CORRELATION_HEADER, "")
        try:
            return str(uuid.UUID(given))
        except ValueError:
            return str(uuid.uuid4())

    @staticmethod
    def _decoded(body: bytes) -> object:
        if not body:
            return None
        try:
            return json.loads(body.decode("utf-8"))
        except ValueError:
            return body.decode("utf-8", errors="replace")
