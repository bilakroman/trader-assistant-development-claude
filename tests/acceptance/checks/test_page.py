"""Browser checks against http://web:8080 with headless Chromium: AC-I1-02, 03, 04, 05."""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timedelta

from acceptance.bridge import HostBridge
from acceptance.browser import BrowserSession
from acceptance.config import Settings
from acceptance.contracts import ContractKind, ContractValidator
from acceptance.kafka import ParsedMessage, TopicTap, ValidatedView
from acceptance.polling import Poller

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


def _closed_candle_times(candles: list[ParsedMessage]) -> set[datetime]:
    return {_parse_time(m.payload["open_time"]) for m in candles if m.body["type"] == "candle.closed"}


def _newest_run_with(messages: list[ParsedMessage], minimum: int) -> list[ParsedMessage] | None:
    """The most recently started run (its first observed event has sequence 1) once it has enough events."""
    runs: dict[str, list[ParsedMessage]] = {}
    for message in messages:
        runs.setdefault(message.payload["run_id"], []).append(message)
    started = [run for run in runs.values() if run[0].payload["sequence"] == 1]
    if started and len(started[-1]) >= minimum:
        return started[-1]
    return None


def _event_times_of_run(events: ValidatedView, run_id: str) -> list[str]:
    return [m.payload["event_time"] for m in events.refresh() if m.payload["run_id"] == run_id]


def test_AC_I1_04(settings: Settings, validator: ContractValidator) -> None:
    """A fresh run's events: sequence 1..4, 5 minutes apart, on closed candles; the page lists the same."""
    interval_s = settings.candle_interval_s
    candle_tap = TopicTap(settings.kafka_bootstrap, CANDLES_TOPIC, from_beginning=True)
    event_tap = TopicTap(settings.kafka_bootstrap, EVENTS_TOPIC, from_beginning=False)
    event_tap.start()
    candle_tap.start()
    poller = Poller(0.25)
    try:
        candles = ValidatedView(candle_tap, ContractKind.CANDLE_MESSAGE, validator)
        events = ValidatedView(event_tap, ContractKind.STRATEGY_EVENT_MESSAGE, validator)
        with BrowserSession(settings.web_url, validator) as browser:
            # The browser is ready before the restart; the page opens right after it, before the first event
            # of the new run, and never sees events of the run that was replaced.
            page = browser.new_chart_page()
            HostBridge(settings.run_dir / "bridge").request(RESTART_OPERATION, RESTART_TIMEOUT_S)
            page.open()
            page.wait_until(lambda s: s.candle_count >= HISTORY_CANDLES, PAGE_LOAD_BUDGET_S, "300 candles")
            window_s = (EVENT_WINDOW_INTERVALS + EVENT_WINDOW_SLACK_INTERVALS) * interval_s
            run_events = poller.until(
                lambda: _newest_run_with(events.refresh(), EVENTS_EXPECTED),
                window_s,
                "four events of one run",
            )
            sequences = [int(m.payload["sequence"]) for m in run_events]
            assert sequences == list(range(1, len(sequences) + 1)), f"sequences {sequences}"
            times = [_parse_time(m.payload["event_time"]) for m in run_events]
            gaps = {later - earlier for earlier, later in zip(times, times[1:], strict=False)}
            assert gaps == {EVENT_SPACING}, f"gaps between events: {sorted(gaps)}"
            run_id = run_events[0].payload["run_id"]
            for message in run_events:
                payload = message.payload
                assert payload["run_id"] == run_id
                assert message.body["message_id"] == payload["event_id"], "message_id differs from event_id"
                expected_id = str(uuid.uuid5(uuid.UUID(run_id), str(payload["sequence"])))
                assert payload["event_id"] == expected_id, (
                    f"{payload['event_id']} is not UUIDv5(run_id, sequence)"
                )
            all_ids = [m.payload["event_id"] for m in events.refresh()]
            assert len(all_ids) == len(set(all_ids)), "two events share an event_id"
            catch_up_s = CATCH_UP_INTERVALS * interval_s
            poller.until_true(
                lambda: set(times) <= _closed_candle_times(candles.refresh()),
                catch_up_s,
                "every event_time to equal the open_time of a closed candle",
            )
            snapshot = page.wait_until(
                lambda s: list(s.marker_times) == _event_times_of_run(events, run_id),
                catch_up_s,
                "marker-times equal to the event times of the run",
            )
            assert snapshot.marker_count == len(snapshot.marker_times)
            page.traffic.verify()
    finally:
        candle_tap.stop()
        event_tap.stop()


def test_AC_I1_05(settings: Settings, validator: ContractValidator) -> None:
    """After a reload the candles are back, no marker is restored, the next one is drawn within 6 x T."""
    interval_s = settings.candle_interval_s
    with BrowserSession(settings.web_url, validator) as browser:
        page = browser.new_chart_page()
        page.open()
        page.wait_until(lambda s: s.candle_count >= HISTORY_CANDLES, PAGE_LOAD_BUDGET_S, "300 candles")
        page.wait_until(
            lambda s: s.marker_count >= MARKERS_BEFORE_RELOAD,
            MARKER_WAIT_INTERVALS * interval_s,
            "two markers",
        )
        page.traffic.verify()
        page.reload()
        after = page.wait_until(
            lambda s: s.candle_count >= HISTORY_CANDLES, PAGE_LOAD_BUDGET_S, "300 candles after reload"
        )
        assert after.marker_count == 0, f"{after.marker_count} markers right after the reload"
        restored = page.wait_until(
            lambda s: s.marker_count >= 1, MARKER_AFTER_RELOAD_INTERVALS * interval_s, "the first new marker"
        )
        assert restored.marker_count == 1, f"{restored.marker_count} markers at once"
        page.traffic.verify()
