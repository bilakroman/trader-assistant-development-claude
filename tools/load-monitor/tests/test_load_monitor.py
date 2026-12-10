from __future__ import annotations

import io
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from load_monitor.attribution import AgentScope, HeavyReport
from load_monitor.cli import Application
from load_monitor.collector import Collector, ProcParser, Sampler
from load_monitor.host import DockerParser, ProcessLineage, PsParser
from load_monitor.model import CSV_HEADER, LoadMonitorError, LoadSample, Settings, SettingsReader
from load_monitor.monitor import Monitor
from load_monitor.ports import ContainerInfo, ProcessInfo
from load_monitor.storage import CsvLog, CsvReader, InstanceFile, LoadFiles

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
STEP = 1.0
TOTAL_KIB = 1000000
LOADAVG = "1.50 1.20 0.90 2/512 12345\n"
MEMINFO = (
    "MemTotal: 16000000 kB\nMemFree: 100 kB\nMemAvailable: 8000000 kB\n"
    "SwapTotal: 2000000 kB\nSwapFree: 1500000 kB\n"
)
REPOSITORY = Path("/repo")


class FakeClock:
    def __init__(self, now: datetime, on_sleep: Callable[[FakeClock], None] | None = None) -> None:
        self.current = now
        self.on_sleep = on_sleep

    def now(self) -> datetime:
        return self.current

    def sleep(self, seconds: float) -> None:
        self.current += timedelta(seconds=seconds)
        if self.on_sleep is not None:
            self.on_sleep(self)


class FakeProc:
    def loadavg(self) -> str:
        return LOADAVG

    def meminfo(self) -> str:
        return MEMINFO


class CountingStop:
    """Stops after a number of waits and moves the clock like real waiting would."""

    def __init__(self, clock: FakeClock, rows: int) -> None:
        self._clock = clock
        self._rows = rows
        self.intervals: list[float] = []

    def wait(self, seconds: float) -> bool:
        self.intervals.append(seconds)
        self._clock.sleep(seconds)
        return len(self.intervals) >= self._rows


class FakeProcesses:
    def __init__(self, items: list[ProcessInfo] | None = None, error: str | None = None) -> None:
        self._items = items or []
        self._error = error

    def processes(self) -> list[ProcessInfo]:
        if self._error:
            raise LoadMonitorError(self._error)
        return self._items


class FakeContainers:
    def __init__(self, items: list[ContainerInfo] | None = None, error: str | None = None) -> None:
        self._items = items or []
        self._error = error

    def containers(self) -> list[ContainerInfo]:
        if self._error:
            raise LoadMonitorError(self._error)
        return self._items


class FakeTable:
    def __init__(self) -> None:
        self.live: set[int] = set()
        self.terminated: list[int] = []

    def is_collector(self, pid: int) -> bool:
        return pid in self.live

    def terminate(self, pid: int) -> None:
        self.terminated.append(pid)
        self.live.discard(pid)


class FakeSpawner:
    def __init__(self, table: FakeTable, pid: int = 4242) -> None:
        self._table = table
        self._pid = pid
        self.started: list[Path] = []

    def spawn(self, log_path: Path) -> int:
        self.started.append(log_path)
        self._table.live.add(self._pid)
        return self._pid


def settings_for(directory: Path, **overrides: str) -> Settings:
    environment = {
        "LOAD_MONITOR_DIR": str(directory),
        "LOAD_SAMPLE_S": "1",
        "LOAD_POLL_S": "1",
        "LOAD_WARN_S": "10",
        "LOAD_HIGH_S": "5",
        "LOAD_MEM_S": "5",
        "LOAD_WAIT_MAX_S": "30",
        "LOAD_AGENT_ROOTS": "/repo",
        **overrides,
    }
    return SettingsReader(environment, Path("/home/x"), REPOSITORY).read()


def sample_at(offset_s: float, load1: float = 1.0, available: int = 500000) -> LoadSample:
    return LoadSample(NOW + timedelta(seconds=offset_s), load1, available, TOTAL_KIB, 0)


def write_samples(path: Path, samples: list[LoadSample]) -> None:
    log = CsvLog(path)
    for sample in samples:
        log.append(sample)


def run_monitor(
    directory: Path, clock: FakeClock, heavy: HeavyReport | None = None, **overrides: str
) -> tuple[int, str]:
    settings = settings_for(directory, **overrides)
    report = heavy or HeavyReport(FakeProcesses(), FakeContainers(), AgentScope((REPOSITORY,), "ta"))
    out = io.StringIO()
    result = Monitor(settings, LoadFiles(directory, settings.tag), clock, report, out).wait()
    return result.code, out.getvalue() + "\n".join(result.message)


def feeder(path: Path, load1: float = 1.0, available: int = 500000) -> Callable[[FakeClock], None]:
    """Appends one fresh row at every sleep, like a running collector."""

    def feed(clock: FakeClock) -> None:
        CsvLog(path).append(LoadSample(clock.now(), load1, available, TOTAL_KIB, 0))

    return feed


class TestSampleAndSettings:
    def test_sample_row_has_utc_time_and_round_trips(self) -> None:
        sample = sample_at(0, 2.5)

        assert sample.to_row()[0] == "2026-12-05T12:00:00+00:00"
        assert LoadSample.from_row(sample.to_row()) == sample

    def test_bad_row_is_an_error(self) -> None:
        with pytest.raises(LoadMonitorError):
            LoadSample.from_row(["yesterday", "x", "1", "2", "3"])

    def test_defaults(self, tmp_path: Path) -> None:
        settings = SettingsReader({}, tmp_path, REPOSITORY).read()

        assert settings.directory == tmp_path / ".claude" / "dev-monitoring"
        assert (settings.tag, settings.mem_full_percent, settings.warn, settings.high) == ("dev", 2, 5, 7)
        assert (settings.warn_s, settings.high_s, settings.mem_s, settings.wait_max_s) == (
            600,
            300,
            300,
            21600,
        )
        assert settings.stale_after_s() == 60
        assert settings.agent_roots == (REPOSITORY,)

    def test_default_file_name_has_a_tag_that_names_no_iteration(self, tmp_path: Path) -> None:
        settings = SettingsReader({}, tmp_path, REPOSITORY).read()

        path = LoadFiles(tmp_path, settings.tag).path_for(NOW.date())

        assert path.name == "load-2026-12-05-dev.csv"

    def test_load_tag_sets_the_iteration_tag_in_the_file_name(self, tmp_path: Path) -> None:
        settings = SettingsReader({"LOAD_TAG": "i7"}, tmp_path, REPOSITORY).read()

        path = LoadFiles(tmp_path, settings.tag).path_for(NOW.date())

        assert (settings.tag, path.name) == ("i7", "load-2026-12-05-i7.csv")

    def test_default_roots_include_the_worktrees_directory_when_it_exists(self, tmp_path: Path) -> None:
        repository = tmp_path / "repo"
        (tmp_path / "repo-worktrees").mkdir()

        settings = SettingsReader({}, tmp_path, repository).read()

        assert settings.agent_roots == (repository, tmp_path / "repo-worktrees")

    @pytest.mark.parametrize(
        ("name", "value"), [("LOAD_WARN", "many"), ("LOAD_WARN_S", "-1"), ("LOAD_TAG", "../x")]
    )
    def test_bad_setting_is_an_error(self, name: str, value: str) -> None:
        with pytest.raises(LoadMonitorError, match=name):
            SettingsReader({name: value}, Path("/home/x"), REPOSITORY).read()

    @pytest.mark.parametrize("value", ["5", "9.9", "16"])
    def test_collector_interval_outside_ten_to_fifteen_is_refused(self, value: str) -> None:
        settings = SettingsReader({"LOAD_SAMPLE_S": value}, Path("/home/x"), REPOSITORY).read()

        with pytest.raises(LoadMonitorError, match="LOAD_SAMPLE_S"):
            settings.collector_interval_s()


class TestCollector:
    def test_rows_have_header_values_and_growing_times(self, tmp_path: Path) -> None:
        clock = FakeClock(NOW)
        settings = settings_for(tmp_path, LOAD_SAMPLE_S="12")
        files = LoadFiles(tmp_path, "i5")
        stop = CountingStop(clock, 4)

        Collector(Sampler(FakeProc(), clock, ProcParser()), files, clock, stop, 12).run()

        lines = files.path_for(NOW.date()).read_text().splitlines()
        assert lines[0] == ",".join(CSV_HEADER)
        assert len(lines) == 5
        assert lines[1] == "2026-12-05T12:00:00+00:00,1.5,8000000,16000000,500000"
        assert [row.time for row in CsvReader(files.path_for(NOW.date())).samples()] == [
            NOW + timedelta(seconds=12 * index) for index in range(4)
        ]
        assert stop.intervals == [12, 12, 12, 12]
        assert settings.collector_interval_s() == 12

    def test_meminfo_without_a_field_is_an_error(self) -> None:
        class Broken(FakeProc):
            def meminfo(self) -> str:
                return "MemTotal: 1 kB\n"

        with pytest.raises(LoadMonitorError, match="MemAvailable"):
            Sampler(Broken(), FakeClock(NOW), ProcParser()).take()

    def test_bad_loadavg_is_an_error(self) -> None:
        with pytest.raises(LoadMonitorError):
            ProcParser().load1("")

    def test_new_tag_creates_a_new_file_and_leaves_the_old_one_alone(self, tmp_path: Path) -> None:
        clock = FakeClock(NOW)
        old = LoadFiles(tmp_path, "i4").path_for(NOW.date())
        write_samples(old, [sample_at(-60)])
        before = old.read_text()

        Collector(
            Sampler(FakeProc(), clock, ProcParser()),
            LoadFiles(tmp_path, "i5"),
            clock,
            CountingStop(clock, 2),
            12,
        ).run()

        assert old.read_text() == before
        assert (tmp_path / "load-2026-12-05-i5.csv").is_file()

    def test_start_on_a_new_day_creates_a_new_file(self, tmp_path: Path) -> None:
        files = LoadFiles(tmp_path, "i5")
        first = FakeClock(NOW)
        Collector(Sampler(FakeProc(), first, ProcParser()), files, first, CountingStop(first, 1), 12).run()
        first_text = files.path_for(NOW.date()).read_text()
        second = FakeClock(NOW + timedelta(days=1))

        Collector(Sampler(FakeProc(), second, ProcParser()), files, second, CountingStop(second, 1), 12).run()

        assert files.path_for(NOW.date()).read_text() == first_text
        assert (tmp_path / "load-2026-12-06-i5.csv").is_file()

    def test_running_collector_keeps_its_file_over_midnight(self, tmp_path: Path) -> None:
        clock = FakeClock(datetime(2026, 12, 5, 23, 59, 50, tzinfo=UTC))
        files = LoadFiles(tmp_path, "i5")

        Collector(Sampler(FakeProc(), clock, ProcParser()), files, clock, CountingStop(clock, 3), 12).run()

        assert sorted(path.name for path in tmp_path.iterdir()) == ["load-2026-12-05-i5.csv"]
        assert len(CsvReader(files.path_for(date(2026, 12, 5))).samples()) == 3


class TestFiles:
    def test_old_file_is_requested_and_not_deleted(self, tmp_path: Path) -> None:
        old = tmp_path / "load-2026-10-01-i4.csv"
        old.write_text("x")
        recent = tmp_path / "load-2026-12-01-i5.csv"
        recent.write_text("y")
        files = LoadFiles(tmp_path, "i5")

        text = files.request_cleanup(NOW.date())

        assert text is not None
        assert "load-2026-10-01-i4.csv  65 days" in text
        assert "load-2026-12-01-i5.csv" not in text
        assert (tmp_path / "cleanup-request.txt").read_text() == text
        assert files.pending_request() == text
        assert old.is_file() and recent.is_file()

    def test_no_request_without_old_files(self, tmp_path: Path) -> None:
        files = LoadFiles(tmp_path, "i5")

        assert files.request_cleanup(NOW.date()) is None
        assert files.pending_request() is None

    def test_newest_by_modification_time(self, tmp_path: Path) -> None:
        older = tmp_path / "load-2026-12-04-i5.csv"
        newer = tmp_path / "load-2026-12-03-i5.csv"
        older.write_text("a")
        newer.write_text("b")
        import os

        os.utime(older, (1, 1))

        assert LoadFiles(tmp_path, "i5").newest() == newer

    def test_damaged_last_row_is_ignored_but_a_damaged_middle_row_is_not(self, tmp_path: Path) -> None:
        path = tmp_path / "load-2026-12-05-i5.csv"
        header = ",".join(CSV_HEADER)
        good = ",".join(sample_at(0).to_row())
        path.write_text(f"{header}\n{good}\n2026-12-05T12:00\n")
        assert len(CsvReader(path).samples()) == 1
        path.write_text(f"{header}\n2026-12\n{good}\n")
        with pytest.raises(LoadMonitorError):
            CsvReader(path).samples()

    def test_file_without_header_is_an_error(self, tmp_path: Path) -> None:
        path = tmp_path / "load-2026-12-05-i5.csv"
        path.write_text("a,b\n")

        with pytest.raises(LoadMonitorError, match="header"):
            CsvReader(path).samples()


class TestMonitor:
    def test_load_above_warn_for_longer_than_limit_is_critical(self, tmp_path: Path) -> None:
        path = LoadFiles(tmp_path, "i5").path_for(NOW.date())
        write_samples(path, [sample_at(index, 6.0) for index in range(12)])

        code, text = run_monitor(tmp_path, FakeClock(NOW + timedelta(seconds=11)))

        assert code == 0
        assert "load above 5 for more than 10 s in a row" in text
        assert "observed 11 s" in text
        assert "maximum load 6" in text

    def test_load_above_high_for_longer_than_limit_is_critical(self, tmp_path: Path) -> None:
        path = LoadFiles(tmp_path, "i5").path_for(NOW.date())
        write_samples(path, [sample_at(index, 8.0) for index in range(7)])

        code, text = run_monitor(tmp_path, FakeClock(NOW + timedelta(seconds=6)))

        assert code == 0
        assert "load above 7 for more than 5 s in a row" in text

    def test_memory_fully_used_for_longer_than_limit_is_critical(self, tmp_path: Path) -> None:
        path = LoadFiles(tmp_path, "i5").path_for(NOW.date())
        write_samples(path, [sample_at(index, 1.0, 10000) for index in range(7)])

        code, text = run_monitor(tmp_path, FakeClock(NOW + timedelta(seconds=6)))

        assert code == 0
        assert "memory fully used" in text
        assert "minimum available 1.00 %" in text

    def test_memory_just_above_the_share_is_not_critical(self, tmp_path: Path) -> None:
        path = LoadFiles(tmp_path, "i5").path_for(NOW.date())
        write_samples(path, [sample_at(index, 1.0, 20001) for index in range(7)])
        clock = FakeClock(NOW + timedelta(seconds=6), feeder(path, available=20001))

        code, _ = run_monitor(tmp_path, clock, LOAD_WAIT_MAX_S="5")

        assert code == 3

    def test_short_high_load_and_single_peak_end_with_timeout_only(self, tmp_path: Path) -> None:
        path = LoadFiles(tmp_path, "i5").path_for(NOW.date())
        write_samples(path, [sample_at(0, 1.0), sample_at(1, 20.0)])
        clock = FakeClock(NOW + timedelta(seconds=1), feeder(path))

        code, text = run_monitor(tmp_path, clock)

        assert code == 3
        assert "TIMEOUT" in text

    def test_load_above_warn_but_not_long_enough_ends_with_timeout(self, tmp_path: Path) -> None:
        path = LoadFiles(tmp_path, "i5").path_for(NOW.date())
        write_samples(path, [sample_at(index, 6.0) for index in range(9)])
        clock = FakeClock(NOW + timedelta(seconds=8), feeder(path, 1.0))

        code, _ = run_monitor(tmp_path, clock)

        assert code == 3

    def test_run_that_ended_earlier_is_not_critical(self, tmp_path: Path) -> None:
        path = LoadFiles(tmp_path, "i5").path_for(NOW.date())
        write_samples(path, [sample_at(index, 9.0) for index in range(12)] + [sample_at(12, 1.0)])
        clock = FakeClock(NOW + timedelta(seconds=12), feeder(path))

        code, _ = run_monitor(tmp_path, clock)

        assert code == 3

    def test_old_newest_row_means_the_collector_stopped(self, tmp_path: Path) -> None:
        path = LoadFiles(tmp_path, "i5").path_for(NOW.date())
        write_samples(path, [sample_at(0)])

        code, text = run_monitor(tmp_path, FakeClock(NOW + timedelta(seconds=5)))

        assert code == 4
        assert "make load-collector-start" in text

    def test_missing_directory_is_an_error_that_names_it(self, tmp_path: Path) -> None:
        missing = tmp_path / "absent"

        with pytest.raises(LoadMonitorError, match="absent"):
            run_monitor(missing, FakeClock(NOW))

    def test_start_line_is_the_only_output_while_waiting(self, tmp_path: Path) -> None:
        path = LoadFiles(tmp_path, "i5").path_for(NOW.date())
        write_samples(path, [sample_at(0)])
        clock = FakeClock(NOW, feeder(path))
        settings = settings_for(tmp_path)
        out = io.StringIO()
        heavy = HeavyReport(FakeProcesses(), FakeContainers(), AgentScope((REPOSITORY,), "ta"))

        Monitor(settings, LoadFiles(tmp_path, "i5"), clock, heavy, out).wait()

        assert len(out.getvalue().splitlines()) == 1

    def test_message_lists_agent_load_only(self, tmp_path: Path) -> None:
        path = LoadFiles(tmp_path, "i5").path_for(NOW.date())
        write_samples(path, [sample_at(index, 9.0) for index in range(7)])
        heavy = HeavyReport(
            FakeProcesses(
                [ProcessInfo(1, 90.0, "systemd", Path("/")), ProcessInfo(2, 50.0, "pytest", Path("/repo/x"))]
            ),
            FakeContainers(
                [ContainerInfo("ta-api", 30.0, "ta-test", None), ContainerInfo("db", 80.0, "other", None)]
            ),
            AgentScope((REPOSITORY,), "ta"),
        )

        code, text = run_monitor(tmp_path, FakeClock(NOW + timedelta(seconds=6)), heavy)

        assert code == 0
        assert "pytest" in text and "ta-api" in text
        assert "systemd" not in text and "db " not in text


class TestAttribution:
    scope = AgentScope((Path("/repo"), Path("/repo-worktrees")), "trader-assistant")

    def test_lists_at_most_five_of_each_heaviest_first(self) -> None:
        processes = [ProcessInfo(n, float(n), f"job{n}", Path(f"/repo/w{n}")) for n in range(1, 9)]
        containers = [ContainerInfo(f"ta-c{n}", float(n), "ta-test", None) for n in range(1, 9)]

        lines = HeavyReport(FakeProcesses(processes), FakeContainers(containers), self.scope).lines()

        process_lines = [line for line in lines if "pid " in line]
        container_lines = [line for line in lines if "ta-c" in line]
        assert [line.split()[1] for line in process_lines] == ["8", "7", "6", "5", "4"]
        assert [line.split()[0] for line in container_lines] == ["ta-c8", "ta-c7", "ta-c6", "ta-c5", "ta-c4"]

    def test_own_pid_and_ancestors_are_never_listed(self) -> None:
        processes = [
            ProcessInfo(10, 89.0, "python3 -m load_monitor wait-critical", Path("/repo")),
            ProcessInfo(9, 1.0, "make load-wait-critical", Path("/repo")),
            ProcessInfo(2, 50.0, "pytest", Path("/repo/x")),
        ]
        report = HeavyReport(FakeProcesses(processes), FakeContainers(), self.scope, frozenset({10, 9}))

        text = "\n".join(report.lines())

        assert "pytest" in text
        assert "wait-critical" not in text and "make load" not in text

    def test_lineage_contains_own_pid_and_parent(self) -> None:
        import os

        pids = ProcessLineage(os.getpid()).pids()

        assert os.getpid() in pids
        assert os.getppid() in pids or os.getppid() == 1

    def test_scope_rules_for_containers(self) -> None:
        owns = self.scope.owns_container
        assert owns(ContainerInfo("a", 1, "ta-test-set", None))
        assert owns(ContainerInfo("a", 1, "trader-assistant", None))
        assert owns(ContainerInfo("a", 1, "x", Path("/repo-worktrees/a/deploy")))
        assert not owns(ContainerInfo("a", 1, "x", Path("/elsewhere")))
        assert not owns(ContainerInfo("a", 1, "", None))

    def test_directory_beside_the_root_with_the_same_prefix_is_not_under_it(self) -> None:
        assert not self.scope.owns_process(ProcessInfo(1, 1, "x", Path("/repository-other")))

    def test_unreadable_sources_say_the_choice_is_by_complexity_and_list_nothing(self) -> None:
        report = HeavyReport(FakeProcesses(error="ps failed"), FakeContainers(error="no docker"), self.scope)

        text = "\n".join(report.lines())

        assert text.count("complexity and duration of the agents' tasks") == 2
        assert "pid" not in text

    def test_processes_without_readable_directories_cannot_be_told_apart(self) -> None:
        report = HeavyReport(
            FakeProcesses([ProcessInfo(1, 99.0, "systemd", None)]), FakeContainers(), self.scope
        )

        text = "\n".join(report.lines())

        assert "complexity and duration" in text
        assert "systemd" not in text

    def test_ps_text_is_parsed(self) -> None:
        text = "  101  45.5 python3 -m pytest -q\n  7  0.1 /sbin/init\n"

        assert PsParser().parse(text) == [(101, 45.5, "python3 -m pytest -q"), (7, 0.1, "/sbin/init")]

    def test_ps_garbage_is_an_error(self) -> None:
        with pytest.raises(LoadMonitorError):
            PsParser().parse("abc def ghi\n")

    def test_docker_text_is_joined_by_name(self) -> None:
        listing = "ta-api\tta-test\t/repo/deploy\nplain\t\t\n"
        statistics = "ta-api\t12.50%\nplain\t0.00%\ngone\t5%\n"

        found = DockerParser().parse(listing, statistics)

        assert found == [
            ContainerInfo("ta-api", 12.5, "ta-test", Path("/repo/deploy")),
            ContainerInfo("plain", 0.0, "", None),
        ]


class TestApplication:
    def build(
        self, directory: Path, **environment: str
    ) -> tuple[Application, FakeTable, FakeSpawner, io.StringIO, io.StringIO]:
        table = FakeTable()
        spawner = FakeSpawner(table)
        out, err = io.StringIO(), io.StringIO()
        env = {"LOAD_MONITOR_DIR": str(directory), **environment}
        app = Application(FakeClock(NOW), out, err, env, Path("/repo/tools/load-monitor"), spawner, table)
        return app, table, spawner, out, err

    def test_second_start_starts_nothing_and_says_so(self, tmp_path: Path) -> None:
        app, _, spawner, out, _ = self.build(tmp_path)

        assert app.run(["start"]) == 0
        assert app.run(["start"]) == 0

        assert len(spawner.started) == 1
        assert "already runs" in out.getvalue()

    def test_stop_ends_the_process_and_clears_the_pid_file(self, tmp_path: Path) -> None:
        app, table, _, out, _ = self.build(tmp_path)
        app.run(["start"])

        assert app.run(["stop"]) == 0

        assert table.terminated == [4242]
        assert InstanceFile(tmp_path, table).running_pid() is None
        assert "collector stopped" in out.getvalue()

    def test_stop_without_a_collector_is_not_an_error(self, tmp_path: Path) -> None:
        app, _, _, out, _ = self.build(tmp_path)

        assert app.run(["stop"]) == 0
        assert "does not run" in out.getvalue()

    def test_stale_pid_file_does_not_block_a_start(self, tmp_path: Path) -> None:
        app, table, spawner, _, _ = self.build(tmp_path)
        InstanceFile(tmp_path, table).record(999)

        app.run(["start"])

        assert len(spawner.started) == 1

    def test_start_prints_the_cleanup_request_and_deletes_nothing(self, tmp_path: Path) -> None:
        old = tmp_path / "load-2026-01-01-i1.csv"
        old.write_text("x")
        app, _, _, out, _ = self.build(tmp_path)

        app.run(["start"])

        assert "load-2026-01-01-i1.csv" in out.getvalue()
        assert old.is_file()
        app.run(["status"])
        assert "cleanup request" in out.getvalue()

    def test_start_with_a_bad_interval_is_an_error(self, tmp_path: Path) -> None:
        app, _, spawner, _, err = self.build(tmp_path, LOAD_SAMPLE_S="1")

        assert app.run(["start"]) == 1
        assert "LOAD_SAMPLE_S" in err.getvalue()
        assert spawner.started == []

    def test_status_shows_rows_of_the_newest_file(self, tmp_path: Path) -> None:
        write_samples(LoadFiles(tmp_path, "i5").path_for(NOW.date()), [sample_at(0), sample_at(12)])
        app, _, _, out, _ = self.build(tmp_path)

        assert app.run(["status"]) == 0
        assert "2 rows" in out.getvalue()
        assert "not running" in out.getvalue()

    def test_wait_critical_on_an_empty_directory_exits_one_and_names_it(self, tmp_path: Path) -> None:
        app, _, _, _, err = self.build(tmp_path)

        assert app.run(["wait-critical"]) == 1
        assert str(tmp_path) in err.getvalue()

    def test_wait_critical_prints_the_message_and_returns_its_code(self, tmp_path: Path) -> None:
        write_samples(LoadFiles(tmp_path, "i5").path_for(NOW.date()), [sample_at(-600)])
        app, _, _, out, _ = self.build(tmp_path)

        assert app.run(["wait-critical"]) == 4
        assert "make load-collector-start" in out.getvalue()
