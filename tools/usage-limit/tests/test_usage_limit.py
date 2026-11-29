from __future__ import annotations

import io
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from usage_limit.cli import Application
from usage_limit.host import SnapshotCodec, SnapshotFile
from usage_limit.install import StatusLineInstaller
from usage_limit.model import LimitWindow, StaleUsageError, UsageLimitError, UsageSnapshot
from usage_limit.policy import UsageLevel, UsagePolicy
from usage_limit.statusline import SessionDataParser, StatusLine, StatusLineRenderer
from usage_limit.watch import ResumeWatcher, StopWaitResult, StopWatcher, UsageReader

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
RESET = NOW + timedelta(hours=2)
MAX_AGE = timedelta(seconds=180)


class FakeClock:
    def __init__(self, now: datetime) -> None:
        self.current = now
        self.slept: list[float] = []

    def now(self) -> datetime:
        return self.current

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.current += timedelta(seconds=seconds)


class MemoryStore:
    def __init__(self, snapshots: list[UsageSnapshot | None]) -> None:
        self._snapshots = snapshots
        self.merged: list[UsageSnapshot] = []

    def read(self) -> UsageSnapshot | None:
        return self._snapshots[0] if len(self._snapshots) == 1 else self._snapshots.pop(0)

    def merge(self, snapshot: UsageSnapshot) -> UsageSnapshot:
        self.merged.append(snapshot)
        return snapshot


class MemoryLog:
    def __init__(self) -> None:
        self.messages: list[str] = []

    def write(self, message: str) -> None:
        self.messages.append(message)


def snapshot(
    five_hour: float = 40.0, written_at: datetime = NOW, resets_at: datetime = RESET
) -> UsageSnapshot:
    return UsageSnapshot(
        LimitWindow(five_hour, resets_at), LimitWindow(10.0, NOW + timedelta(days=3)), written_at
    )


def session_json(five_hour: float = 42.0, resets_at: float | str = RESET.timestamp()) -> str:
    return json.dumps(
        {
            "model": {"display_name": "Sonnet 5.5"},
            "rate_limits": {
                "five_hour": {"used_percentage": five_hour, "resets_at": resets_at},
                "seven_day": {"used_percentage": 17, "resets_at": (NOW + timedelta(days=3)).timestamp()},
            },
        }
    )


# Model


def test_window_is_empty_after_its_reset() -> None:
    window = LimitWindow(95.0, RESET)
    assert window.used_at(RESET - timedelta(seconds=1)) == 95.0
    assert window.used_at(RESET) == 0.0


def test_window_rejects_a_negative_share() -> None:
    with pytest.raises(UsageLimitError):
        LimitWindow(-1.0, RESET)


def test_window_rejects_a_naive_reset_time() -> None:
    with pytest.raises(UsageLimitError):
        LimitWindow(1.0, datetime(2026, 11, 28, 12, 0))


def test_same_window_keeps_the_larger_share() -> None:
    newer_but_idle = LimitWindow(40.0, RESET + timedelta(seconds=1))
    assert newer_but_idle.merged_with(LimitWindow(88.0, RESET)) == LimitWindow(
        88.0, RESET + timedelta(seconds=1)
    )


def test_later_window_replaces_an_earlier_one() -> None:
    later = LimitWindow(3.0, RESET + timedelta(hours=5))
    assert later.merged_with(LimitWindow(95.0, RESET)) == later
    assert LimitWindow(95.0, RESET).merged_with(later) == later


def test_snapshot_merge_keeps_a_window_the_new_snapshot_lacks() -> None:
    stored = snapshot(50.0)
    new = UsageSnapshot(None, None, NOW + timedelta(minutes=1))
    merged = new.merged_with(stored)
    assert merged.five_hour == stored.five_hour
    assert merged.written_at == NOW + timedelta(minutes=1)


def test_snapshot_merge_without_stored_returns_itself() -> None:
    new = snapshot()
    assert new.merged_with(None) is new


def test_stale_snapshot_is_refused() -> None:
    with pytest.raises(StaleUsageError, match="old"):
        snapshot(written_at=NOW - timedelta(seconds=181)).ensure_fresh(NOW, MAX_AGE)


def test_fresh_snapshot_is_accepted() -> None:
    snapshot(written_at=NOW - timedelta(seconds=180)).ensure_fresh(NOW, MAX_AGE)


def test_missing_five_hour_window_is_refused() -> None:
    with pytest.raises(UsageLimitError):
        UsageSnapshot(None, None, NOW).five_hour_window()


# Policy


@pytest.mark.parametrize(
    ("share", "level"),
    [
        (84.9, UsageLevel.NORMAL),
        (85.0, UsageLevel.HOLD_HEAVY),
        (89.9, UsageLevel.HOLD_HEAVY),
        (90, UsageLevel.PAUSE),
    ],
)
def test_policy_levels(share: float, level: UsageLevel) -> None:
    assert UsagePolicy().level(share) is level


def test_policy_rejects_thresholds_in_the_wrong_order() -> None:
    with pytest.raises(UsageLimitError):
        UsagePolicy(hold_heavy=95, pause=90)


# Snapshot file


def test_file_round_trip(tmp_path: Path) -> None:
    store = SnapshotFile(tmp_path / "usage.json", SnapshotCodec())
    assert store.read() is None
    stored = store.merge(snapshot(61.0))
    assert store.read() == stored == snapshot(61.0)


def test_file_merge_keeps_the_larger_share_of_another_session(tmp_path: Path) -> None:
    store = SnapshotFile(tmp_path / "usage.json", SnapshotCodec())
    store.merge(snapshot(88.0))
    store.merge(snapshot(40.0, written_at=NOW + timedelta(minutes=1)))
    stored = store.read()
    assert stored is not None
    assert stored.five_hour_window().used_percentage == 88.0
    assert stored.written_at == NOW + timedelta(minutes=1)


def test_file_merge_replaces_a_damaged_file(tmp_path: Path) -> None:
    path = tmp_path / "usage.json"
    path.write_text("{not json")
    store = SnapshotFile(path, SnapshotCodec())
    store.merge(snapshot(12.0))
    assert store.read() == snapshot(12.0)


def test_reading_a_damaged_file_fails(tmp_path: Path) -> None:
    path = tmp_path / "usage.json"
    path.write_text("[]")
    with pytest.raises(UsageLimitError):
        SnapshotFile(path, SnapshotCodec()).read()


# Status line


def test_parser_reads_unix_reset_times() -> None:
    data = SessionDataParser().parse(session_json(), NOW)
    assert data.model_name == "Sonnet 5.5"
    assert data.snapshot is not None
    assert data.snapshot.five_hour == LimitWindow(42.0, RESET)


def test_parser_reads_iso_reset_times() -> None:
    data = SessionDataParser().parse(session_json(resets_at="2026-11-28T14:00:00Z"), NOW)
    assert data.snapshot is not None
    assert data.snapshot.five_hour_window().resets_at == RESET


def test_parser_without_limits_returns_no_snapshot() -> None:
    assert SessionDataParser().parse('{"model": {}}', NOW).snapshot is None


def test_parser_rejects_non_json() -> None:
    with pytest.raises(UsageLimitError):
        SessionDataParser().parse("nope", NOW)


def test_renderer_shows_shares_and_reset() -> None:
    line = StatusLineRenderer(UTC).render("Sonnet 5.5", snapshot(42.4), NOW)
    assert line == "Sonnet 5.5 · 5h 42% ↻14:00 · 7d 10%"


def test_renderer_without_data() -> None:
    assert StatusLineRenderer(UTC).render(None, None, NOW) == "5h n/a · 7d n/a"


def test_status_line_stores_the_limits() -> None:
    store = MemoryStore([None])
    line = StatusLine(SessionDataParser(), store, StatusLineRenderer(UTC), FakeClock(NOW)).run(session_json())
    assert store.merged[0].five_hour == LimitWindow(42.0, RESET)
    assert line.startswith("Sonnet 5.5 · 5h 42%")


def test_status_line_without_limits_shows_the_stored_ones() -> None:
    store = MemoryStore([snapshot(70.0)])
    line = StatusLine(SessionDataParser(), store, StatusLineRenderer(UTC), FakeClock(NOW)).run("{}")
    assert store.merged == []
    assert "5h 70%" in line


# Reader and watchers


def test_reader_gives_the_level() -> None:
    reading = UsageReader(MemoryStore([snapshot(86.0)]), UsagePolicy(), FakeClock(NOW), MAX_AGE).current()
    assert reading.level is UsageLevel.HOLD_HEAVY
    assert "5h 86%" in reading.describe(UTC)


def test_reader_counts_a_reset_window_as_empty() -> None:
    stale_window = snapshot(95.0, resets_at=NOW - timedelta(minutes=1))
    reading = UsageReader(MemoryStore([stale_window]), UsagePolicy(), FakeClock(NOW), MAX_AGE).current()
    assert reading.level is UsageLevel.NORMAL


def test_reader_fails_without_data() -> None:
    with pytest.raises(UsageLimitError, match="no usage data"):
        UsageReader(MemoryStore([None]), UsagePolicy(), FakeClock(NOW), MAX_AGE).current()


def test_stop_watcher_ends_at_the_pause_threshold() -> None:
    clock = FakeClock(NOW)
    store = MemoryStore(
        [
            snapshot(80.0),
            snapshot(89.0, NOW + timedelta(seconds=30)),
            snapshot(91.0, NOW + timedelta(seconds=60)),
        ]
    )
    reader = UsageReader(store, UsagePolicy(), clock, MAX_AGE)
    result, reading = StopWatcher(
        reader, clock, timedelta(seconds=30), timedelta(hours=1), MemoryLog()
    ).wait()
    assert result is StopWaitResult.PAUSE
    assert reading is not None and reading.used_percentage == 91.0
    assert clock.slept == [30, 30]


def test_stop_watcher_times_out() -> None:
    clock = FakeClock(NOW)
    reader = UsageReader(
        MemoryStore([snapshot(10.0, written_at=NOW + timedelta(hours=2))]), UsagePolicy(), clock, MAX_AGE
    )
    result, _ = StopWatcher(reader, clock, timedelta(seconds=30), timedelta(seconds=60), MemoryLog()).wait()
    assert result is StopWaitResult.TIMEOUT
    assert clock.slept == [30, 30]


def test_stop_watcher_waits_on_through_stale_data() -> None:
    clock = FakeClock(NOW)
    log = MemoryLog()
    store = MemoryStore(
        [
            snapshot(10.0, written_at=NOW - timedelta(hours=1)),
            snapshot(10.0, written_at=NOW - timedelta(hours=1)),
            snapshot(92.0, written_at=NOW + timedelta(seconds=60)),
        ]
    )
    reader = UsageReader(store, UsagePolicy(), clock, MAX_AGE)
    result, reading = StopWatcher(reader, clock, timedelta(seconds=30), timedelta(hours=1), log).wait()
    assert result is StopWaitResult.PAUSE
    assert reading is not None and reading.used_percentage == 92.0
    assert clock.slept == [30, 30]
    assert len(log.messages) == 2
    assert log.messages[0].startswith("warning: usage data is")
    assert log.messages[1] == "usage data is fresh again"


def test_stop_watcher_times_out_without_a_fresh_reading() -> None:
    clock = FakeClock(NOW)
    log = MemoryLog()
    reader = UsageReader(
        MemoryStore([snapshot(10.0, written_at=NOW - timedelta(hours=1))]), UsagePolicy(), clock, MAX_AGE
    )
    result, reading = StopWatcher(reader, clock, timedelta(seconds=30), timedelta(seconds=60), log).wait()
    assert result is StopWaitResult.TIMEOUT
    assert reading is None
    assert len(log.messages) == 1


def test_stop_watcher_fails_without_usage_data() -> None:
    clock = FakeClock(NOW)
    reader = UsageReader(MemoryStore([None]), UsagePolicy(), clock, MAX_AGE)
    with pytest.raises(UsageLimitError, match="no usage data"):
        StopWatcher(reader, clock, timedelta(seconds=30), timedelta(hours=1), MemoryLog()).wait()


def test_resume_time_is_the_reset_plus_the_margin() -> None:
    watcher = ResumeWatcher(
        MemoryStore([snapshot()]), FakeClock(NOW), timedelta(minutes=5), timedelta(hours=6)
    )
    assert watcher.resume_time() == RESET + timedelta(minutes=5)


def test_resume_watcher_waits_until_the_time() -> None:
    clock = FakeClock(NOW)
    ResumeWatcher(MemoryStore([snapshot()]), clock, timedelta(minutes=5), timedelta(hours=6)).wait(
        NOW + timedelta(seconds=70)
    )
    assert clock.now() == NOW + timedelta(seconds=70)
    assert clock.slept == [30, 30, 10]


def test_resume_watcher_returns_at_once_for_a_past_time() -> None:
    clock = FakeClock(NOW)
    ResumeWatcher(MemoryStore([snapshot()]), clock, timedelta(minutes=5), timedelta(hours=6)).wait(NOW)
    assert clock.slept == []


def test_resume_watcher_refuses_a_too_long_wait() -> None:
    watcher = ResumeWatcher(
        MemoryStore([snapshot()]), FakeClock(NOW), timedelta(minutes=5), timedelta(hours=1)
    )
    with pytest.raises(UsageLimitError, match="further ahead"):
        watcher.wait(NOW + timedelta(hours=2))


def test_resume_watcher_fails_without_data() -> None:
    with pytest.raises(UsageLimitError):
        ResumeWatcher(MemoryStore([None]), FakeClock(NOW), timedelta(0), timedelta(hours=1)).resume_time()


# Installer


def make_tool(tmp_path: Path) -> Path:
    source = tmp_path / "tool"
    (source / "usage_limit").mkdir(parents=True)
    (source / "usage-limit").write_text("#!/bin/sh\n")
    (source / "usage_limit" / "cli.py").write_text("")
    return source


def test_installer_copies_the_tool_and_keeps_other_settings(tmp_path: Path) -> None:
    config = tmp_path / "claude"
    config.mkdir()
    (config / "settings.json").write_text('{"theme": "dark"}')
    command = StatusLineInstaller(make_tool(tmp_path), config, 60).install()
    settings = json.loads((config / "settings.json").read_text())
    assert settings["theme"] == "dark"
    assert settings["statusLine"] == {"type": "command", "command": command, "refreshInterval": 60}
    assert (config / "usage-limit" / "usage_limit" / "cli.py").exists()


def test_installer_updates_its_own_status_line(tmp_path: Path) -> None:
    config = tmp_path / "claude"
    config.mkdir()
    installer = StatusLineInstaller(make_tool(tmp_path), config, 60)
    installer.install()
    installer.install()


def test_installer_refuses_a_foreign_status_line(tmp_path: Path) -> None:
    config = tmp_path / "claude"
    config.mkdir()
    (config / "settings.json").write_text('{"statusLine": {"type": "command", "command": "other"}}')
    with pytest.raises(UsageLimitError, match="another status line"):
        StatusLineInstaller(make_tool(tmp_path), config, 60).install()


# Application


def run_app(
    tmp_path: Path, arguments: list[str], stdin: str = "", now: datetime = NOW
) -> tuple[int, str, str]:
    stdout, stderr = io.StringIO(), io.StringIO()
    app = Application(FakeClock(now), io.StringIO(stdin), stdout, stderr, tmp_path)
    code = app.run(["--file", str(tmp_path / "usage.json"), *arguments])
    return code, stdout.getvalue(), stderr.getvalue()


@pytest.mark.parametrize(("share", "code"), [(50.0, 0), (86.0, 3), (90.0, 4)])
def test_check_exit_codes(tmp_path: Path, share: float, code: int) -> None:
    run_app(tmp_path, ["statusline"], session_json(share))
    assert run_app(tmp_path, ["check"])[0] == code


def test_check_without_data_fails(tmp_path: Path) -> None:
    code, _, stderr = run_app(tmp_path, ["check"])
    assert code == 1
    assert "no usage data" in stderr


def test_statusline_shows_an_error_in_the_line(tmp_path: Path) -> None:
    code, stdout, _ = run_app(tmp_path, ["statusline"], "garbage")
    assert code == 0
    assert stdout.startswith("usage: error")


def test_wait_stop_reports_the_pause(tmp_path: Path) -> None:
    run_app(tmp_path, ["statusline"], session_json(93.0))
    code, stdout, _ = run_app(tmp_path, ["wait-stop"])
    assert code == 0
    assert "PAUSE" in stdout


def test_wait_stop_waits_on_through_stale_data(tmp_path: Path) -> None:
    run_app(tmp_path, ["statusline"], session_json(93.0), now=NOW - timedelta(hours=1))
    code, stdout, _ = run_app(tmp_path, ["wait-stop", "--timeout", "60"])
    assert code == 3
    assert "warning: usage data is" in stdout
    assert "TIMEOUT" in stdout


def test_wait_resume_reports_the_resume(tmp_path: Path) -> None:
    run_app(tmp_path, ["statusline"], session_json(93.0, resets_at=(NOW - timedelta(minutes=10)).timestamp()))
    code, stdout, _ = run_app(tmp_path, ["wait-resume"])
    assert code == 0
    assert "RESUME" in stdout
