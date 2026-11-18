"""Browser checks against http://web:8080 with headless Chromium: AC-I1-02, 03, 04, 05."""

from __future__ import annotations

import time
from datetime import datetime, timedelta

from acceptance.browser import BrowserSession
from acceptance.config import Settings
from acceptance.contracts import ContractValidator

CANDLES_TOPIC = "market.candles.v1"
EVENTS_TOPIC = "strategy.events.v1"
HISTORY_CANDLES = 300
PAGE_LOAD_BUDGET_S = 10.0
SAMPLE_INTERVAL_S = 0.1
WATCH_INTERVALS = 6
MIN_CLOSE_CHANGES = 2
MIN_NEW_CANDLES = 4
EVENT_WINDOW_INTERVALS = 22
EVENT_WINDOW_SLACK_INTERVALS = 2
CATCH_UP_INTERVALS = 3
EVENTS_EXPECTED = 4
EVENT_SPACING = timedelta(minutes=5)
MARKERS_BEFORE_RELOAD = 2
MARKER_WAIT_INTERVALS = 14
MARKER_AFTER_RELOAD_INTERVALS = 6
CONNECTED = "connected"
RESTART_OPERATION = "restart-strategy"
RESTART_TIMEOUT_S = 180.0


def _parse_time(text: str) -> datetime:
    return datetime.fromisoformat(text)


def test_AC_I1_02(settings: Settings, validator: ContractValidator) -> None:
    """Within 10 s the chart has >= 300 candles, the synthetic label is visible, the status is connected."""
    with BrowserSession(settings.web_url, validator) as browser:
        page = browser.new_chart_page()
        page.open()
        page.wait_until(
            lambda s: (
                s.candle_count >= HISTORY_CANDLES
                and s.synthetic_label_visible
                and s.connection_status == CONNECTED
            ),
            PAGE_LOAD_BUDGET_S,
            "300 candles, visible synthetic label and 'connected'",
        )
        page.traffic.verify()


def test_AC_I1_03(settings: Settings, validator: ContractValidator) -> None:
    """Over 6 x T the last close changes at least twice inside one candle, 4 candles are added, no reload."""
    with BrowserSession(settings.web_url, validator) as browser:
        page = browser.new_chart_page()
        page.open()
        first = page.wait_until(
            lambda s: s.candle_count >= HISTORY_CANDLES, PAGE_LOAD_BUDGET_S, "300 candles"
        )
        page.mark_as_loaded()
        navigations = page.traffic.main_frame_navigations
        close_changes = 0
        previous = first
        open_times = [first.last_open_time]
        deadline = time.monotonic() + WATCH_INTERVALS * settings.candle_interval_s
        last = first
        while time.monotonic() < deadline:
            last = page.snapshot()
            if last.has_chart:
                if last.last_open_time == previous.last_open_time and last.last_close != previous.last_close:
                    close_changes += 1
                if last.last_open_time != open_times[-1]:
                    open_times.append(last.last_open_time)
                previous = last
            time.sleep(SAMPLE_INTERVAL_S)
        assert close_changes >= MIN_CLOSE_CHANGES, (
            f"last close changed {close_changes} times within one candle"
        )
        assert last.candle_count - first.candle_count >= MIN_NEW_CANDLES, (
            f"{first.candle_count} -> {last.candle_count}"
        )
        # Merge rules: an old or duplicate version never adds a candle and never moves the last candle back.
        assert open_times == sorted(set(open_times)), f"the last candle moved back or repeated: {open_times}"
        new_candles = len(open_times) - 1
        assert last.candle_count - first.candle_count == new_candles, (
            f"{new_candles} new candles but the count grew by {last.candle_count - first.candle_count}"
        )
        assert page.is_same_document() and page.traffic.main_frame_navigations == navigations, (
            "the page was reloaded"
        )
        page.traffic.verify()
