"""Headless Chromium access: a page object for the chart and an observer that validates its traffic."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from types import TracebackType
from typing import Any
from urllib.parse import urlparse

from playwright.sync_api import (
    Browser,
    BrowserContext,
    Error,
    Frame,
    Page,
    Playwright,
    Request,
    Response,
    WebSocket,
    sync_playwright,
)

from acceptance.account import ThrowawayAccount
from acceptance.contracts import ContractKind, ContractValidator, ContractViolationError
from acceptance.jsontypes import JsonObject
from acceptance.polling import Poller, PollTimeoutError
from acceptance.restroutes import RestRoutes

API_PATH_PREFIX = "/api/"
HTTP_OK = 200
PROXY_ERROR_STATUSES = (502, 503, 504)
FLOOD_FRAME_PREFIX = "not json "
PAGE_POLL_INTERVAL_S = 0.25
NAVIGATION_TIMEOUT_MS = 15_000
CHROMIUM_ARGUMENTS = ("--no-sandbox", "--disable-dev-shm-usage")
CONNECTED = "connected"
RELOAD_MARKER_SCRIPT = "window.__acceptanceLoadMarker = true"
RELOAD_MARKER_PROBE = "window.__acceptanceLoadMarker === true"

SNAPSHOT_SCRIPT = """
() => {
  const byId = (id) => document.querySelector(`[data-testid="${id}"]`);
  const visible = (element) => {
    if (!element) return false;
    const box = element.getBoundingClientRect();
    const style = getComputedStyle(element);
    return box.width > 0 && box.height > 0 && style.visibility !== "hidden" && style.display !== "none";
  };
  const chart = byId("chart");
  const markers = byId("marker-times");
  const status = byId("connection-status");
  return {
    hasChart: chart !== null,
    candleCount: chart ? chart.getAttribute("data-candle-count") : null,
    lastOpenTime: chart ? chart.getAttribute("data-last-open-time") : null,
    lastClose: chart ? chart.getAttribute("data-last-close") : null,
    markerCount: chart ? chart.getAttribute("data-marker-count") : null,
    markerTimes: markers ? markers.textContent : null,
    syntheticLabelVisible: visible(byId("synthetic-label")),
    connectionStatus: status ? status.textContent : null,
  };
}
"""


SOCKET_CAPTURE_SCRIPT = """
(() => {
  const Native = window.WebSocket;
  window.__sockets = [];
  window.WebSocket = new Proxy(Native, {
    construct(target, args) {
      const socket = new target(...args);
      window.__sockets.push(socket);
      return socket;
    },
  });
})();
"""
FLOOD_SCRIPT = """
(count) => {
  const socket = window.__sockets[window.__sockets.length - 1];
  for (let i = 0; i < count; i++) { socket.send("not json " + i); }
}
"""

STATE_SCRIPT = """
() => {
  const byId = (id) => document.querySelector(`[data-testid="${id}"]`);
  const text = (id) => { const e = byId(id); return e ? e.textContent.trim() : null; };
  const attr = (id, name) => { const e = byId(id); return e ? e.getAttribute(name) : null; };
  const visible = (id) => {
    const element = byId(id);
    if (!element) return false;
    const box = element.getBoundingClientRect();
    const style = getComputedStyle(element);
    return box.width > 0 && box.height > 0 && style.visibility !== "hidden" && style.display !== "none";
  };
  const list = (id) => (text(id) || "").split(",").map((p) => p.trim()).filter((p) => p !== "");
  const positional = (id) => {
    const value = text(id) || "";
    return value === "" ? [] : value.split(",").map((p) => p.trim());
  };
  const timeframeButtons = Array.from(document.querySelectorAll('[data-testid^="timeframe-"]')).map(
    (e) => e.getAttribute("data-testid").slice("timeframe-".length)
  ).filter((n) => /^[MH][0-9]+$/.test(n));
  const pressed = ["M1", "M3", "M5", "M15", "H1"].filter(
    (n) => attr("timeframe-" + n, "aria-pressed") === "true"
  );
  const disabled = (id) => { const e = byId(id); return e ? e.disabled : null; };
  return {
    loginFormVisible: visible("login-form"),
    loginErrorVisible: visible("login-error"),
    chartPresent: byId("chart") !== null,
    chartTimeframe: attr("chart", "data-timeframe"),
    candleCount: Number(attr("chart", "data-candle-count") || 0),
    lastOpenTime: attr("chart", "data-last-open-time") || "",
    lastClose: attr("chart", "data-last-close") || "",
    markerTimes: list("marker-times"),
    markerCandleTimes: list("marker-candle-times"),
    markerLabels: list("marker-labels"),
    runState: text("run-state"),
    runId: attr("run-state", "data-run-id"),
    runReason: attr("run-state", "data-reason"),
    startDisabled: disabled("run-start"),
    stopDisabled: disabled("run-stop"),
    dataUnavailable: visible("data-unavailable"),
    sectionChart: text("section-status-chart"),
    sectionRun: text("section-status-run"),
    sectionMarkers: text("section-status-markers"),
    freshness: text("data-freshness"),
    freshnessAge: attr("data-freshness", "data-age-seconds"),
    timeZone: text("time-zone"),
    connectionStatus: text("connection-status"),
    pressedTimeframes: pressed,
    syntheticLabelVisible: visible("synthetic-label"),
    logoutVisible: visible("logout"),
    markerTypes: list("marker-types"),
    markerSides: list("marker-sides"),
    markerTexts: positional("marker-texts"),
    markerTimeframes: positional("marker-timeframes"),
    markerColours: list("marker-colours"),
    markerTooltips: (text("marker-tooltips") || "").split(" | ").filter((p) => p !== ""),
    sourceLabel: text("source-label"),
    dataSource: attr("source-label", "data-source"),
    dataInstrument: attr("source-label", "data-instrument"),
    replayCursor: text("replay-cursor"),
    replayCursorTime: attr("replay-cursor", "data-time"),
    replayFinished: visible("replay-finished"),
    timeframeButtons: timeframeButtons,
    replayControl: text("replay-pause"),
    replayControlDisabled: disabled("replay-pause"),
    replayPaused: visible("replay-paused"),
    replayPausedText: text("replay-paused"),
    replayError: text("replay-error"),
  };
}
"""


@dataclass(frozen=True)
class PageState:
    """Every stable selector of docs/acceptance.md read at one instant."""

    login_form_visible: bool
    login_error_visible: bool
    chart_present: bool
    chart_timeframe: str
    candle_count: int
    last_open_time: str
    last_close: str
    marker_times: tuple[str, ...]
    marker_candle_times: tuple[str, ...]
    marker_labels: tuple[str, ...]
    run_state: str
    run_id: str
    run_reason: str
    start_disabled: bool
    stop_disabled: bool
    data_unavailable: bool
    section_chart: str
    section_run: str
    section_markers: str
    freshness: str
    freshness_age: str
    time_zone: str
    connection_status: str
    pressed_timeframes: tuple[str, ...]
    synthetic_label_visible: bool
    logout_visible: bool
    marker_types: tuple[str, ...] = ()
    marker_sides: tuple[str, ...] = ()
    marker_texts: tuple[str, ...] = ()
    marker_timeframes: tuple[str, ...] = ()
    source_label: str = ""
    data_source: str = ""
    data_instrument: str = ""
    replay_cursor: str = ""
    replay_cursor_time: str = ""
    replay_finished: bool = False
    timeframe_buttons: tuple[str, ...] = ()
    marker_colours: tuple[str, ...] = ()
    marker_tooltips: tuple[str, ...] = ()
    replay_control: str = ""
    replay_control_disabled: bool = False
    replay_paused: bool = False
    replay_paused_text: str = ""
    replay_error: str = ""

    @classmethod
    def from_page(cls, raw: JsonObject) -> PageState:
        """Convert the values read by STATE_SCRIPT."""
        return cls(
            login_form_visible=bool(raw["loginFormVisible"]),
            login_error_visible=bool(raw["loginErrorVisible"]),
            chart_present=bool(raw["chartPresent"]),
            chart_timeframe=raw["chartTimeframe"] or "",
            candle_count=int(raw["candleCount"]),
            last_open_time=raw["lastOpenTime"],
            last_close=raw["lastClose"],
            marker_times=tuple(raw["markerTimes"]),
            marker_candle_times=tuple(raw["markerCandleTimes"]),
            marker_labels=tuple(raw["markerLabels"]),
            run_state=raw["runState"] or "",
            run_id=raw["runId"] or "",
            run_reason=raw["runReason"] or "",
            start_disabled=bool(raw["startDisabled"]),
            stop_disabled=bool(raw["stopDisabled"]),
            data_unavailable=bool(raw["dataUnavailable"]),
            section_chart=raw["sectionChart"] or "",
            section_run=raw["sectionRun"] or "",
            section_markers=raw["sectionMarkers"] or "",
            freshness=raw["freshness"] or "",
            freshness_age=raw["freshnessAge"] or "",
            time_zone=raw["timeZone"] or "",
            connection_status=raw["connectionStatus"] or "",
            pressed_timeframes=tuple(raw["pressedTimeframes"]),
            synthetic_label_visible=bool(raw["syntheticLabelVisible"]),
            logout_visible=bool(raw["logoutVisible"]),
            marker_types=tuple(raw.get("markerTypes", [])),
            marker_sides=tuple(raw.get("markerSides", [])),
            marker_texts=tuple(raw.get("markerTexts", [])),
            marker_timeframes=tuple(raw.get("markerTimeframes", [])),
            source_label=raw.get("sourceLabel") or "",
            data_source=raw.get("dataSource") or "",
            data_instrument=raw.get("dataInstrument") or "",
            replay_cursor=raw.get("replayCursor") or "",
            replay_cursor_time=raw.get("replayCursorTime") or "",
            replay_finished=bool(raw.get("replayFinished", False)),
            timeframe_buttons=tuple(raw.get("timeframeButtons", [])),
            marker_colours=tuple(raw.get("markerColours", [])),
            marker_tooltips=tuple(raw.get("markerTooltips", [])),
            replay_control=raw.get("replayControl") or "",
            replay_control_disabled=bool(raw.get("replayControlDisabled")),
            replay_paused=bool(raw.get("replayPaused", False)),
            replay_paused_text=raw.get("replayPausedText") or "",
            replay_error=raw.get("replayError") or "",
        )

    @classmethod
    def absent(cls) -> PageState:
        """The state while the page is in navigation."""
        return cls.from_page(
            {
                "loginFormVisible": False,
                "loginErrorVisible": False,
                "chartPresent": False,
                "chartTimeframe": None,
                "candleCount": 0,
                "lastOpenTime": "",
                "lastClose": "",
                "markerTimes": [],
                "markerCandleTimes": [],
                "markerLabels": [],
                "runState": None,
                "runId": None,
                "runReason": None,
                "startDisabled": True,
                "stopDisabled": True,
                "dataUnavailable": False,
                "sectionChart": None,
                "sectionRun": None,
                "sectionMarkers": None,
                "freshness": None,
                "freshnessAge": None,
                "timeZone": None,
                "connectionStatus": None,
                "pressedTimeframes": [],
                "syntheticLabelVisible": False,
                "logoutVisible": False,
            }
        )


@dataclass(frozen=True)
class ChartSnapshot:
    """The state of the page elements named in docs/acceptance.md, read at one instant."""

    has_chart: bool
    candle_count: int
    last_open_time: str
    last_close: str
    marker_count: int
    marker_times: tuple[str, ...]
    synthetic_label_visible: bool
    connection_status: str

    @classmethod
    def absent(cls) -> ChartSnapshot:
        """The state while the page has not rendered the chart."""
        return cls(False, 0, "", "", 0, (), False, "")

    @classmethod
    def from_page(cls, raw: JsonObject) -> ChartSnapshot:
        """Convert the values read by SNAPSHOT_SCRIPT."""
        times = (raw["markerTimes"] or "").strip()
        return cls(
            has_chart=bool(raw["hasChart"]),
            candle_count=int(raw["candleCount"] or 0),
            last_open_time=raw["lastOpenTime"] or "",
            last_close=raw["lastClose"] or "",
            marker_count=int(raw["markerCount"] or 0),
            marker_times=tuple(part.strip() for part in times.split(",") if part.strip()),
            synthetic_label_visible=bool(raw["syntheticLabelVisible"]),
            connection_status=(raw["connectionStatus"] or "").strip(),
        )


class TrafficObserver:
    """Records the WebSocket frames and API responses of a page and validates them against the contract."""

    def __init__(self, page: Page, validator: ContractValidator) -> None:
        """Start observing page."""
        self._page = page
        self._validator = validator
        self._received: list[str] = []
        self._sent: list[str] = []
        self._api_bodies: list[tuple[str, str, int, str]] = []
        self._main_frame_navigations = 0
        self._requests: list[tuple[str, str]] = []
        page.on("request", self._on_request)
        page.on("websocket", self._on_websocket)
        page.on("response", self._on_response)
        page.on("framenavigated", self._on_navigated)

    @property
    def main_frame_navigations(self) -> int:
        """How many times the main frame navigated, reloads included."""
        return self._main_frame_navigations

    def verify(self) -> None:
        """Validate everything recorded so far; raise ContractViolationError on the first invalid item."""
        for text in self._received:
            self._validate_frame(ContractKind.WS_SERVER_MESSAGE, text, "ws:browser-received")
        for text in self._sent:
            if text.startswith(FLOOD_FRAME_PREFIX):
                continue  # sent invalid on purpose (flood_socket)
            self._validate_frame(ContractKind.WS_CLIENT_MESSAGE, text, "ws:browser-sent")
        for method, url, status, text in self._api_bodies:
            kind = RestRoutes.kind_of(method, url, status)
            if kind is not None and text:
                self._validate_frame(kind, text, f"rest:browser {url}")

    def requests_since(self, mark: int) -> list[tuple[str, str]]:
        """(method, url) of the API requests the page made after the mark."""
        return self._requests[mark:]

    def last_items(self, fragment: str) -> list[JsonObject]:
        """The `items` of the latest successful API response whose URL contains the fragment."""
        bodies = [
            text
            for _, url, status, text in self._api_bodies
            if fragment in url and status == HTTP_OK and text
        ]
        if not bodies:
            raise AssertionError(f"the page received no successful response of {fragment}")
        items = json.loads(bodies[-1]).get("items")
        if not isinstance(items, list):
            raise AssertionError(f"the response of {fragment} has no items: {bodies[-1][:200]}")
        return items

    def request_mark(self) -> int:
        """A position in the request log."""
        return len(self._requests)

    def received_text_frames(self) -> list[str]:
        """Server frames recorded so far (JSON text)."""
        return list(self._received)

    def received_frames(self) -> int:
        """Number of server frames recorded."""
        return len(self._received)

    def _validate_frame(self, kind: ContractKind, text: str, source: str) -> None:
        try:
            decoded: JsonObject = json.loads(text)
        except ValueError as error:
            raise ContractViolationError(f"{source}: not JSON: {text[:200]!r}") from error
        self._validator.validate(kind, decoded, source)

    def _on_websocket(self, websocket: WebSocket) -> None:
        websocket.on("framereceived", self._on_frame_received)
        websocket.on("framesent", self._on_frame_sent)

    def _on_frame_received(self, payload: str | bytes) -> None:
        self._received.append(payload if isinstance(payload, str) else payload.decode("utf-8"))

    def _on_frame_sent(self, payload: str | bytes) -> None:
        self._sent.append(payload if isinstance(payload, str) else payload.decode("utf-8"))

    def _on_response(self, response: Response) -> None:
        if API_PATH_PREFIX not in response.url:
            return
        if response.status in PROXY_ERROR_STATUSES and "html" in response.headers.get("content-type", ""):
            # web's own error page while the gateway is down: not a gateway response, so no gateway contract.
            return
        method = response.request.method
        try:
            self._api_bodies.append((method, response.url, response.status, response.text()))
        except Error:
            self._api_bodies.append((method, response.url, response.status, ""))

    def _on_request(self, request: Request) -> None:
        if API_PATH_PREFIX in request.url:
            self._requests.append((request.method, request.url))

    def _on_navigated(self, frame: Frame) -> None:
        if frame == self._page.main_frame:
            self._main_frame_navigations += 1


class ChartPage:
    """Page object of the single page of the web application."""

    def __init__(
        self, page: Page, base_url: str, validator: ContractValidator, context: BrowserContext | None = None
    ) -> None:
        """Wrap page; base_url is the web container as seen from the compose network."""
        self._context = context
        self._page = page
        self._base_url = base_url
        self._poller = Poller(PAGE_POLL_INTERVAL_S)
        self.traffic = TrafficObserver(page, validator)

    def open(self) -> None:
        """Start loading the page without waiting for it, so that the time budget includes loading."""
        self._page.goto(self._base_url + "/", wait_until="commit")

    def reload(self) -> None:
        """Reload the page."""
        self._page.reload(wait_until="commit")

    def state(self) -> PageState:
        """Read every acceptance element; a page in navigation gives the empty state."""
        try:
            raw: JsonObject = self._page.evaluate(STATE_SCRIPT)
        except Error:
            return PageState.absent()
        return PageState.from_page(raw)

    def wait_for(
        self, predicate: Callable[[PageState], bool], timeout_s: float, description: str
    ) -> PageState:
        """Poll the page state until predicate holds; the failure message shows the last state seen."""
        last = PageState.absent()

        def probe() -> PageState | None:
            nonlocal last
            last = self.state()
            return last if predicate(last) else None

        try:
            return self._poller.until(probe, timeout_s, description)
        except PollTimeoutError as timeout:
            raise PollTimeoutError(f"{timeout}; last page state: {last}") from timeout

    def click(self, testid: str) -> None:
        """Click the element with the data-testid."""
        self._page.click(f'[data-testid="{testid}"]')

    def log_in(self, account: ThrowawayAccount, password: str | None = None) -> None:
        """Fill the login form and submit it."""
        self._page.fill('[data-testid="login-username"]', account.username)
        self._page.fill('[data-testid="login-password"]', account.password if password is None else password)
        self._page.click('[data-testid="login-submit"]')

    def cookies(self) -> list[dict[str, Any]]:
        """Cookies of the browser context."""
        if self._context is None:
            raise RuntimeError("this page has no context")
        return [dict(cookie) for cookie in self._context.cookies()]

    def session_cookie_value(self) -> str:
        """The ta_session value held by the browser."""
        for cookie in self.cookies():
            if cookie["name"] == "ta_session":
                return str(cookie["value"])
        raise AssertionError("the browser holds no ta_session cookie")

    def close(self) -> None:
        """Close the page (and its context)."""
        if self._context is not None:
            self._context.close()

    def flood_socket(self, frames: int) -> None:
        """Send invalid frames on the application's own WebSocket (needs capture_sockets)."""
        self._page.evaluate(FLOOD_SCRIPT, frames)

    def mark_as_loaded(self) -> None:
        """Set a flag on the current document; it disappears when the page reloads."""
        self._page.evaluate(RELOAD_MARKER_SCRIPT)

    def is_same_document(self) -> bool:
        """Whether the document marked by mark_as_loaded is still the current one."""
        try:
            return bool(self._page.evaluate(RELOAD_MARKER_PROBE))
        except Error:
            return False

    def snapshot(self) -> ChartSnapshot:
        """Read the acceptance elements; an absent chart (or a page in navigation) gives the empty state."""
        try:
            raw: JsonObject = self._page.evaluate(SNAPSHOT_SCRIPT)
        except Error:
            return ChartSnapshot.absent()
        return ChartSnapshot.from_page(raw)

    def wait_until(
        self, predicate: Callable[[ChartSnapshot], bool], timeout_s: float, description: str
    ) -> ChartSnapshot:
        """Poll the page until predicate holds; the failure message shows the last state seen."""
        last = ChartSnapshot.absent()

        def probe() -> ChartSnapshot | None:
            nonlocal last
            last = self.snapshot()
            return last if predicate(last) else None

        try:
            return self._poller.until(probe, timeout_s, description)
        except PollTimeoutError as timeout:
            raise PollTimeoutError(f"{timeout}; last page state: {last}") from timeout


class BrowserSession:
    """Starts Chromium for the duration of a check and always closes it again."""

    def __init__(
        self, base_url: str, validator: ContractValidator, account: ThrowawayAccount | None = None
    ) -> None:
        """Prepare a session against base_url; the harness logs in with account (None: the run's account)."""
        self._base_url = base_url
        self._validator = validator
        self._account = account
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None

    def __enter__(self) -> BrowserSession:
        """Launch headless Chromium."""
        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.launch(headless=True, args=list(CHROMIUM_ARGUMENTS))
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the browser and stop Playwright."""
        if self._browser is not None:
            self._browser.close()
        if self._playwright is not None:
            self._playwright.stop()

    def new_chart_page(
        self,
        *,
        logged_in: bool = True,
        timezone_id: str | None = None,
        capture_sockets: bool = False,
        session_cookie: str | None = None,
    ) -> ChartPage:
        """Open a fresh page in a fresh context; by default the harness has logged in already (AC-I2-17)."""
        if self._browser is None:
            raise RuntimeError("the browser session is not started")
        options: dict[str, Any] = {"timezone_id": timezone_id} if timezone_id else {}
        context = self._browser.new_context(**options)
        context.set_default_timeout(NAVIGATION_TIMEOUT_MS)
        if capture_sockets:
            context.add_init_script(SOCKET_CAPTURE_SCRIPT)
        if session_cookie is not None:
            host = urlparse(self._base_url).hostname or ""
            context.add_cookies(
                [
                    {
                        "name": "ta_session",
                        "value": session_cookie,
                        "domain": host,
                        "path": "/",
                        "httpOnly": True,
                        "sameSite": "Strict",
                    }
                ]
            )
        if logged_in:
            account = self._account or ThrowawayAccount.from_environment()
            reply = context.request.post(
                self._base_url + "/api/v1/session",
                data={"username": account.username, "password": account.password},
            )
            if not reply.ok:
                raise AssertionError(f"the harness could not log in: HTTP {reply.status}")
        return ChartPage(context.new_page(), self._base_url, self._validator, context)
