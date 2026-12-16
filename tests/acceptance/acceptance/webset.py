"""The web set's side of the stub gateway: the scenario it plays, the runs, and the requests web sent it.

The stub gateway (tests/acceptance/stubs, role `gateway`) answers web from the fixture and the oracle
(stubs/feed.py). The checks drive it through its control endpoints, read the candles and stored events through
its REST API (validated by the library like any gateway answer) and assert on the requests web sent it
(docs/design-i4.md, "Service sets", rule 3).
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta

from acceptance.browser import ChartPage, PageState
from acceptance.candlereader import CandleReader
from acceptance.contracts import ContractKind, ContractValidator
from acceptance.jsontypes import JsonObject
from acceptance.markers import ExpectedMarkers, MarkerAssertions
from acceptance.oracle import format_utc, parse_utc
from acceptance.oracleevents import OracleRunEvents
from acceptance.polling import Poller
from acceptance.rest import GatewayApi
from acceptance.stubclient import StubClient

INSTRUMENT = "EURUSD"
GENERATOR = "generator"
REPLAY = "replay"
CANDLES_OPERATION = "listCandles"
EVENTS_OPERATION = "listRunEvents"
START_OPERATION = "startRun"
STOP_OPERATION = "stopRun"
LOGOUT_OPERATION = "logout"
WS_FRAME = "ws-frame"
REST = "rest"
POLL_S = 0.2
REQUEST_WAIT_S = 10.0
RECONNECT_TIMEOUT_S = 90.0
STATUS_POLL_S = 0.1
# Visibility by chart timeframe and labels (contracts/ws-protocol.md, contract set 1.5.0).
EVERY_CHART_TIMEFRAME = "H1"
MARKER_TYPE = "MARKER"
DEFAULT_MARKER_LABEL = "●"
CUSTOM_STRATEGY = "market-structure"


@dataclass(frozen=True)
class RecordedCall:
    """One request web sent to the stub gateway."""

    kind: str
    method: str
    path: str
    query: dict[str, list[str]]
    operation: str
    status: int
    body: object

    @classmethod
    def from_record(cls, record: JsonObject) -> RecordedCall:
        """Convert a record of /_stub/requests."""
        return cls(
            str(record["kind"]),
            str(record["method"]),
            str(record["path"]),
            {str(key): [str(v) for v in values] for key, values in dict(record["query"]).items()},
            str(record["operation"]),
            int(record["status"]),
            record["body"],
        )

    def query_value(self, name: str) -> str | None:
        """The last value of a query parameter."""
        values = self.query.get(name)
        return values[-1] if values else None


class RecordedCalls:
    """The requests web sent after a mark, with the filters the checks need."""

    def __init__(self, calls: Sequence[RecordedCall]) -> None:
        """Wrap calls in the order received."""
        self._calls = list(calls)

    @property
    def all(self) -> list[RecordedCall]:
        """Every call."""
        return list(self._calls)

    def operation(self, operation: str) -> list[RecordedCall]:
        """The REST calls of one operation."""
        return [call for call in self._calls if call.kind == REST and call.operation == operation]

    def candles(self, timeframe: str | None = None) -> list[RecordedCall]:
        """GET /api/v1/candles calls, of one timeframe when given."""
        return [
            call
            for call in self.operation(CANDLES_OPERATION)
            if timeframe is None or call.query_value("timeframe") == timeframe
        ]

    def successful_data(self) -> list[RecordedCall]:
        """REST calls other than login and logout that were answered with success."""
        return [
            call
            for call in self._calls
            if call.kind == REST and call.operation not in ("login", "logout") and 200 <= call.status < 300
        ]

    def subscriptions(self, channel: str) -> list[JsonObject]:
        """The subscriptions web asked for on a channel (subscribe frames)."""
        found: list[JsonObject] = []
        for call in self._calls:
            frame = call.body
            if call.kind != WS_FRAME or not isinstance(frame, dict) or frame.get("action") != "subscribe":
                continue
            subscription = frame.get("subscription")
            if isinstance(subscription, dict) and subscription.get("channel") == channel:
                found.append(subscription)
        return found

    def describe(self) -> str:
        """One line per call for a failure message."""
        return "; ".join(
            f"{c.method} {c.path} {c.query} -> {c.status}" for c in self._calls if c.kind == REST
        )


class StubGateway:
    """Scenario control and records of the stub gateway."""

    def __init__(self, client: StubClient, rest: GatewayApi) -> None:
        """client controls the stub; rest is a session of the stub's REST API (reads, starts)."""
        self._client = client
        self._rest = rest

    @property
    def candles(self) -> CandleReader:
        """The candles the stub serves (what web must show)."""
        return CandleReader(self._rest, INSTRUMENT)

    def generator(self) -> JsonObject:
        """Generator scenario: synthetic history (300 M15, 60 H1 at least), nothing released yet, no run."""
        return self._client.control("scenario", INSTRUMENT, {"mode": GENERATOR})

    def replay(self, history_rows: int | None = None, published: bool = True) -> JsonObject:
        """Replay scenario: history_rows rows published (None: the whole data, finished), no run."""
        body: JsonObject = {"mode": REPLAY, "published": published}
        if history_rows is not None:
            body["history_rows"] = history_rows
        return self._client.control("scenario", INSTRUMENT, body)

    def feed(self, row_interval_ms: int, rows: int | None = None) -> JsonObject:
        """Publish one fixture row every row_interval_ms (generator: in four versions); at most rows rows."""
        body: JsonObject = {"row_interval_ms": row_interval_ms}
        if rows is not None:
            body["rows"] = rows
        return self._client.control("feed", INSTRUMENT, body)

    def pause(self) -> JsonObject:
        """Publish nothing more; the connections stay open."""
        return self._client.control("feed-pause", INSTRUMENT, {})

    def rewind(self) -> JsonObject:
        """The replay starts again at the first row (market-data restarted with from-start)."""
        return self._client.control("rewind", INSTRUMENT, {})

    def source(self) -> JsonObject:
        """GET /api/v1/source of the stub."""
        reply = self._rest.call("GET", "/api/v1/source")
        assert reply.status_code == 200, reply.body
        return reply.body

    def run_state(self, run_id: str, state: str, reason: str | None = None) -> JsonObject:
        """The state the executor reports for a run (published to the `runs` subscribers)."""
        body: JsonObject = {"state": state}
        if reason is not None:
            body["state_reason"] = reason
        return self._client.control("run-state", run_id, body)

    def running_run(self) -> str:
        """A run started through REST and confirmed running; its events follow the released candles."""
        reply = self._rest.call("POST", "/api/v1/runs", json_body={"instrument": INSTRUMENT})
        assert reply.status_code == 202, reply.body
        run_id = str(reply.body["run_id"])
        self.run_state(run_id, "running")
        return run_id

    def finished_run(self, strategy_id: str) -> str:
        """A stopped run of strategy_id over the whole data, every oracle event stored; the latest run."""
        answer = self._client.control(
            "finished-run", strategy_id, {"state": "stopped", "state_reason": "user_request"}
        )
        run: JsonObject = answer["run"]
        return str(run["run_id"])

    def stored_events(self, run_id: str) -> list[JsonObject]:
        """The stored events of a run through REST (every page)."""
        events: list[JsonObject] = []
        after = 0
        while True:
            reply = self._rest.call(
                "GET", f"/api/v1/runs/{run_id}/events", params={"after_sequence": str(after)}
            )
            assert reply.status_code == 200, reply.body
            events.extend(reply.items)
            following = reply.body.get("next_after_sequence")
            if following is None:
                return events
            after = int(following)

    def custom_events(
        self,
        run_id: str,
        events: Sequence[JsonObject],
        publish: bool,
        *,
        unknown_timeframe: bool = False,
    ) -> None:
        """Events the check built: stored for REST and, with publish, sent to the instrument's subscribers.

        unknown_timeframe: the events carry a `details.timeframe` outside the contract on purpose.
        """
        body: JsonObject = {"events": list(events), "publish": publish}
        if unknown_timeframe:
            body["unknown_timeframe"] = True
        self._client.control("run-custom-events", run_id, body)

    def add_unscoped_copies(self, run_id: str, event_times: Sequence[str]) -> list[JsonObject]:
        """Store, without publishing, one copy of the last event of each type that names no timeframe.

        Such an event is drawn on every chart timeframe, so the placement rule stays checked on all of them.
        The copies are placed at event_times (one per type); every stored event of the run is returned.
        """
        stored = self.stored_events(run_id)
        by_type = {str(event["type"]): event for event in stored}
        assert len(event_times) >= len(by_type), f"{len(by_type)} types, {len(event_times)} event times"
        sequence = max(int(event["sequence"]) for event in stored)
        copies: list[JsonObject] = []
        for original, event_time in zip(by_type.values(), event_times, strict=False):
            sequence += 1
            details = {name: value for name, value in original["details"].items() if name != "timeframe"}
            copies.append(
                {
                    **original,
                    "event_id": OracleRunEvents.event_id(run_id, sequence),
                    "sequence": sequence,
                    "event_time": event_time,
                    "details": details,
                }
            )
        self.custom_events(run_id, copies, publish=False)
        return self.stored_events(run_id)

    def wait_events(self, run_id: str, count: int, timeout_s: float) -> list[JsonObject]:
        """Wait until the run has at least count stored events."""
        return Poller(POLL_S).until(
            lambda: found if len(found := self.stored_events(run_id)) >= count else None,
            timeout_s,
            f"{count} stored events of run {run_id}",
        )

    def upstream(self, operation: str, available: bool) -> None:
        """The service behind an operation goes down (502 UPSTREAM_UNAVAILABLE) or comes back."""
        self._client.control("upstream", operation, {"available": available})

    def expire_sessions(self) -> None:
        """Every session ends, as after the idle timeout without an open connection."""
        self._client.control("sessions-expire", "all", {})

    def close_connections(self, code: int) -> int:
        """Close every open /ws connection with code; return how many were open."""
        answer = self._client.close_sockets(code)
        return int(answer["closed"])

    def mark(self) -> int:
        """A position in the record of the stub."""
        return self._client.request_count()

    def calls_since(self, mark: int) -> RecordedCalls:
        """The requests received after mark."""
        return RecordedCalls([RecordedCall.from_record(record) for record in self._client.requests(mark)])

    def wait_call(self, mark: int, operation: str, timeout_s: float = REQUEST_WAIT_S) -> RecordedCall:
        """The first call of operation after mark."""
        return Poller(POLL_S).until(
            lambda: next(iter(self.calls_since(mark).operation(operation)), None),
            timeout_s,
            f"web to call {operation}",
        )


class ConnectionWatch:
    """Watches `connection-status` through a reconnection."""

    def __init__(self, page: ChartPage) -> None:
        """Watch page."""
        self._page = page

    def reconnects(self) -> set[str]:
        """Poll until the page was `reconnecting` and is `connected` again; return the statuses seen."""
        seen: set[str] = set()
        deadline = time.monotonic() + RECONNECT_TIMEOUT_S
        while time.monotonic() < deadline:
            status = self._page.state().connection_status
            seen.add(status)
            if status == "connected" and "reconnecting" in seen:
                return seen
            time.sleep(STATUS_POLL_S)
        raise AssertionError(f"the page did not reconnect; statuses seen: {sorted(seen)}")


class ShownEvents:
    """The stored events the visibility rule draws on a chart timeframe (ws-protocol.md)."""

    def __init__(self, events: Sequence[JsonObject]) -> None:
        """events in the order of their sequence."""
        self._events = list(events)

    def on(self, timeframe: str) -> list[JsonObject]:
        """Events of H1, of this timeframe or of no timeframe, in the order in which markers are listed."""
        visible = [
            event
            for event in self._events
            if event.get("details", {}).get("timeframe") in (None, EVERY_CHART_TIMEFRAME, timeframe)
        ]
        return sorted(visible, key=lambda event: parse_utc(str(event["event_time"])))

    def times(self, timeframe: str) -> list[str]:
        """The event_time values of the events drawn on the timeframe."""
        return [str(event["event_time"]) for event in self.on(timeframe)]

    def labels(self, timeframe: str) -> list[str]:
        """The labels of the events drawn on the timeframe."""
        return [self.label(event) for event in self.on(timeframe)]

    @staticmethod
    def label(event: JsonObject) -> str:
        """The label of an event without marker fields: a MARKER is the default sign, another its text."""
        if event["type"] == MARKER_TYPE:
            return DEFAULT_MARKER_LABEL
        text = str(event["content"]["text"])
        timeframe = event.get("details", {}).get("timeframe")
        return text if timeframe is None else f"{text} ({timeframe})"


class ShownMarkers:
    """Compares the markers of the page with the events the chart timeframe shows."""

    @staticmethod
    def equal(
        page: ChartPage, timeframe: str, events: Sequence[JsonObject], rest_candle_times: list[str]
    ) -> PageState:
        """Times, candles, types, sides and labels equal the visible events on the loaded candles."""
        shown = ShownEvents(events)
        state = MarkerAssertions.equal(page, timeframe, shown.on(timeframe), rest_candle_times)
        loaded = set(rest_candle_times[-state.candle_count :])
        labels = [
            shown.label(event)
            for event in shown.on(timeframe)
            if ExpectedMarkers.containing(str(event["event_time"]), timeframe) in loaded
        ]
        assert list(state.marker_labels) == labels, f"{timeframe}: labels {state.marker_labels} != {labels}"
        return state


class RunEvents:
    """Events of one run built by a check, in the order of their sequence, validated against the contract."""

    def __init__(self, run_id: str, candle_times: Sequence[str], validator: ContractValidator) -> None:
        """candle_times are the open_time values of the chart's candles, oldest first."""
        self._run_id = run_id
        self._candle_times = list(candle_times)
        self._validator = validator
        self._sequence = 0

    def candle_time(self, candles_back: int) -> str:
        """open_time of the chart candle candles_back before the last one."""
        return self._candle_times[-1 - candles_back]

    def event(
        self, kind: str, candles_back: int, text: str, details: JsonObject, minutes: int = 0
    ) -> JsonObject:
        """The next event, `minutes` after the open of its candle; details without the instrument."""
        self._sequence += 1
        moment = parse_utc(self.candle_time(candles_back)) + timedelta(minutes=minutes)
        event: JsonObject = {
            "event_id": OracleRunEvents.event_id(self._run_id, self._sequence),
            "run_id": self._run_id,
            "strategy_id": CUSTOM_STRATEGY,
            "sequence": self._sequence,
            "event_time": format_utc(moment),
            "type": kind,
            "content": {"text": text},
            "details": {"instrument": INSTRUMENT, **details},
        }
        self._validator.validate(ContractKind.STRATEGY_EVENT, event, "stub:custom-event")
        return event
