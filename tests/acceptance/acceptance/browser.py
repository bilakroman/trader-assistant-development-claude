"""Headless Chromium access: a page object for the chart and an observer that validates its traffic."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from types import TracebackType

from playwright.sync_api import Browser, Error, Frame, Page, Playwright, Response, WebSocket, sync_playwright

from acceptance.contracts import ContractKind, ContractValidator, ContractViolationError
from acceptance.jsontypes import JsonObject
from acceptance.polling import Poller, PollTimeoutError

API_PATH_PREFIX = "/api/"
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
        self._api_bodies: list[tuple[str, int, str]] = []
        self._main_frame_navigations = 0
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
            self._validate_frame(ContractKind.WS_CLIENT_MESSAGE, text, "ws:browser-sent")
        for url, status, text in self._api_bodies:
            kind = ContractKind.CANDLE_LIST if status < 400 else ContractKind.PROBLEM
            self._validate_frame(kind, text, f"rest:browser {url}")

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
        try:
            self._api_bodies.append((response.url, response.status, response.text()))
        except Error:
            self._api_bodies.append((response.url, response.status, ""))

    def _on_navigated(self, frame: Frame) -> None:
        if frame == self._page.main_frame:
            self._main_frame_navigations += 1


class ChartPage:
    """Page object of the single page of the web application."""

    def __init__(self, page: Page, base_url: str, validator: ContractValidator) -> None:
        """Wrap page; base_url is the web container as seen from the compose network."""
        self._page = page
        self._base_url = base_url
        self._poller = Poller()
        self.traffic = TrafficObserver(page, validator)

    def open(self) -> None:
        """Start loading the page without waiting for it, so that the time budget includes loading."""
        self._page.goto(self._base_url + "/", wait_until="commit")

    def reload(self) -> None:
        """Reload the page."""
        self._page.reload(wait_until="commit")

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

    def __init__(self, base_url: str, validator: ContractValidator) -> None:
        """Prepare a session against base_url."""
        self._base_url = base_url
        self._validator = validator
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

    def new_chart_page(self) -> ChartPage:
        """Open a fresh page in a fresh context."""
        if self._browser is None:
            raise RuntimeError("the browser session is not started")
        context = self._browser.new_context()
        context.set_default_timeout(NAVIGATION_TIMEOUT_MS)
        return ChartPage(context.new_page(), self._base_url, self._validator)
