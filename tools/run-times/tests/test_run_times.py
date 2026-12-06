import io
from datetime import UTC, datetime
from pathlib import Path

import pytest

from run_times.cli import Application
from run_times.comparison import RunComparison
from run_times.history import RunHistory, RunNotFoundError
from run_times.journal import Journal, JournalError
from run_times.load import CollectorCsv, LoadJoin
from run_times.report import DurationsFile, RunReport
from run_times.timeline import BlockTimeline

HEADER = "time,run,set,block,event,result\n"
RUN_A = "20261206T100000Z-demo"
RUN_B = "20261206T120000Z-demo"

NORMAL = (
    HEADER
    + """2026-12-06T10:00:00Z,r,demo,run,begin,
2026-12-06T10:00:10Z,r,demo,build,begin,
2026-12-06T10:01:10Z,r,demo,build,end,ok
2026-12-06T10:01:10Z,r,demo,checks,begin,
2026-12-06T10:02:10Z,r,demo,tests/a.py::test_one,check,pass
2026-12-06T10:02:10Z,r,demo,tests/a.py::test_two,check,fail
2026-12-06T10:03:10Z,r,demo,checks,end,ok
2026-12-06T10:04:00Z,r,demo,run,end,ok
"""
)

NESTED = (
    HEADER
    + """2026-12-06T10:00:00Z,r,demo,run,begin,
2026-12-06T10:00:10Z,r,demo,checks,begin,
2026-12-06T10:00:20Z,r,demo,restart:db,begin,
2026-12-06T10:00:50Z,r,demo,restart:db,end,ok
2026-12-06T10:01:10Z,r,demo,checks,end,ok
2026-12-06T10:01:40Z,r,demo,run,end,ok
"""
)

UNCLOSED = (
    HEADER
    + """2026-12-06T10:00:00Z,r,demo,run,begin,
2026-12-06T10:00:10Z,r,demo,build,begin,
2026-12-06T10:00:40Z,r,demo,build,end,ok
2026-12-06T10:00:50Z,r,demo,checks,begin,
"""
)

INTERRUPTED = (
    HEADER
    + """2026-12-06T10:00:00Z,r,demo,run,begin,
2026-12-06T10:00:30Z,r,demo,run,end,interrupted
"""
)

GAP = (
    HEADER
    + """2026-12-06T10:00:00Z,r,demo,a,begin,
2026-12-06T10:00:10Z,r,demo,a,end,ok
2026-12-06T10:00:40Z,r,demo,b,begin,
2026-12-06T10:01:00Z,r,demo,b,end,ok
"""
)

BACKWARDS = (
    HEADER
    + """2026-12-06T10:00:10Z,r,demo,a,begin,
2026-12-06T10:00:00Z,r,demo,a,end,ok
"""
)

COLLECTOR = "time,load1,mem_available_kib,mem_total_kib,swap_used_kib\n" + "".join(
    f"2026-12-06T10:{m:02d}:{s:02d}+00:00,{load},{4096 * 1024 - used},{4096 * 1024},0\n"
    for m, s, load, used in [
        (0, 0, 1.0, 1024 * 1024),
        (0, 15, 2.0, 1024 * 1024 + 1024 * 100),
        (0, 30, 4.0, 1024 * 1024 + 1024 * 200),
        (0, 45, 3.0, 1024 * 1024),
        (1, 0, 1.0, 1024 * 1024),
        (1, 15, 2.0, 1024 * 1024),
    ]
)

DURATIONS = """slowest durations
12.50s call tests/a.py::test_one
0.50s setup tests/a.py::test_one
30.00s call tests/a.py::test_two
"""


def seconds(text: str, name: str) -> float:
    return next(b.seconds for b in BlockTimeline(Journal.from_text(text)).blocks if b.name == name)


def test_normal_run_has_blocks_with_own_time_and_share() -> None:
    timeline = BlockTimeline(Journal.from_text(NORMAL))

    assert timeline.total_seconds == 240
    assert seconds(NORMAL, "build") == 60
    assert seconds(NORMAL, "checks") == 120
    assert seconds(NORMAL, "run") == 10 + 50
    assert timeline.unaccounted_seconds == 0
    assert timeline.share(60) == 25.0


def test_nested_blocks_count_no_time_twice() -> None:
    timeline = BlockTimeline(Journal.from_text(NESTED))

    assert seconds(NESTED, "restart:db") == 30
    assert seconds(NESTED, "checks") == 30
    assert seconds(NESTED, "run") == 40
    assert sum(b.seconds for b in timeline.blocks) + timeline.unaccounted_seconds == timeline.total_seconds


def test_unclosed_begin_is_reported_and_closed_at_the_last_row() -> None:
    journal = Journal.from_text(UNCLOSED)

    assert any("checks" in problem and "no end" in problem for problem in journal.problems)
    assert any(span.name == "checks" and span.result == "unclosed" for span in journal.spans)


def test_interrupted_end_is_kept() -> None:
    journal = Journal.from_text(INTERRUPTED)

    assert journal.problems == []
    assert journal.spans[0].result == "interrupted"


def test_gap_between_blocks_is_unaccounted() -> None:
    timeline = BlockTimeline(Journal.from_text(GAP))

    assert timeline.unaccounted_seconds == 30
    assert timeline.total_seconds == 60


def test_time_going_back_is_reported() -> None:
    assert any("before the previous row" in p for p in Journal.from_text(BACKWARDS).problems)


def test_bad_header_and_bad_time_are_errors() -> None:
    with pytest.raises(JournalError):
        Journal.from_text("a,b\n1,2\n")
    with pytest.raises(JournalError):
        Journal.from_text(HEADER + "yesterday,r,s,b,begin,\n")


def test_report_shows_blocks_slowest_checks_and_unaccounted() -> None:
    report = RunReport("run-a", Journal.from_text(GAP), DurationsFile(DURATIONS))

    text = report.render()

    assert "unaccounted" in text
    assert "50.0" in text
    assert text.index("test_two") < text.index("test_one")
    assert "slow" not in text.replace("slowest", "")


def test_report_joins_check_result_to_the_slowest_checks() -> None:
    text = RunReport("a", Journal.from_text(NORMAL), DurationsFile(DURATIONS)).render()

    assert "failed: tests/a.py::test_two" in text
    assert "checks: 2 (pass 1, fail 1, skip 0)" in text


def test_report_warns_about_violations() -> None:
    assert "WARNING" in RunReport("a", Journal.from_text(UNCLOSED), DurationsFile("")).render()


def test_comparison_puts_runs_side_by_side_with_difference_and_dash_for_missing() -> None:
    first = RunReport("one", Journal.from_text(NORMAL), DurationsFile(""))
    second = RunReport("two", Journal.from_text(NESTED), DurationsFile(""))

    text = RunComparison([first, second]).render()

    build = next(line for line in text.splitlines() if line.startswith("build"))
    restart = next(line for line in text.splitlines() if line.startswith("restart:db"))
    assert build.split()[1:] == ["60.0", "-", "-"]
    assert restart.split()[1:] == ["-", "30.0", "-"]
    checks = next(line for line in text.splitlines() if line.startswith("checks"))
    assert checks.split()[-1] == "-90.0"


def test_comparison_needs_two_runs() -> None:
    with pytest.raises(ValueError):
        RunComparison([RunReport("a", Journal.from_text(GAP), DurationsFile(""))])


def write_collector(directory: Path, tag: str = "x") -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"load-2026-12-06-{tag}.csv").write_text(COLLECTOR, encoding="utf-8")


LOADED = (
    HEADER
    + """2026-12-06T10:00:00Z,r,demo,run,begin,
2026-12-06T10:00:10Z,r,demo,long,begin,
2026-12-06T10:00:50Z,r,demo,long,end,ok
2026-12-06T10:00:52Z,r,demo,short,begin,
2026-12-06T10:00:53Z,r,demo,short,end,ok
2026-12-06T10:01:10Z,r,demo,run,end,ok
"""
)


def test_load_join_mean_and_peak_of_load_and_used_memory(tmp_path: Path) -> None:
    write_collector(tmp_path, "any-tag")
    journal = Journal.from_text(LOADED)
    join = LoadJoin(journal, CollectorCsv(tmp_path).rows(journal.begin, journal.end))

    load = join.for_block("long")

    assert load is not None
    assert load.load_mean == 3.0
    assert load.load_peak == 4.0
    assert load.mem_peak_kib == (1024 + 200) * 1024
    assert load.mem_mean_kib == 1124 * 1024
    assert not load.nearest
    assert join.mode == "collector"


def test_short_block_shows_nearest_rows_and_is_marked(tmp_path: Path) -> None:
    write_collector(tmp_path)
    journal = Journal.from_text(LOADED)
    join = LoadJoin(journal, CollectorCsv(tmp_path).rows(journal.begin, journal.end))

    load = join.for_block("short")

    assert load is not None
    assert load.nearest
    assert (load.load_mean, load.load_peak) == (2.0, 3.0)
    assert "(nearest)" in join.cells("short")[0]


def test_collector_reads_files_of_all_days_touched(tmp_path: Path) -> None:
    tmp_path.joinpath("load-2026-12-05-a.csv").write_text(
        "time,load1,mem_available_kib,mem_total_kib,swap_used_kib\n2026-12-05T23:59:45+00:00,9,1,2,0\n",
        encoding="utf-8",
    )
    write_collector(tmp_path)

    rows = CollectorCsv(tmp_path).rows(
        datetime(2026, 12, 5, 23, 59, tzinfo=UTC), datetime(2026, 12, 6, 10, 2, tzinfo=UTC)
    )

    assert rows[0].load1 == 9
    assert len(rows) == 7


SNAPSHOTS = (
    LOADED
    + """2026-12-06T10:00:10Z,r,demo,host,snapshot,load1=0.50 mem_available_kib=3145728
2026-12-06T10:00:50Z,r,demo,host,snapshot,load1=1.50 mem_available_kib=2097152
"""
)


def test_snapshot_fallback_when_collector_has_no_row_in_the_run(tmp_path: Path) -> None:
    journal = Journal.from_text(SNAPSHOTS)
    join = LoadJoin(journal, CollectorCsv(tmp_path).rows(journal.begin, journal.end))

    assert join.mode == "snapshot"
    assert join.header()[0].startswith("snapshot")
    assert join.cells("long") == ["1.00", "1.50", "2048"]
    assert join.cells("short") == ["n/a", "n/a", "n/a"]


def test_collector_row_just_after_the_run_does_not_hide_the_snapshots(tmp_path: Path) -> None:
    tmp_path.joinpath("load-2026-12-06-a.csv").write_text(
        "time,load1,mem_available_kib,mem_total_kib,swap_used_kib\n2026-12-06T10:01:16+00:00,9,1,2,0\n",
        encoding="utf-8",
    )
    journal = Journal.from_text(SNAPSHOTS)
    join = LoadJoin(journal, CollectorCsv(tmp_path).rows(journal.begin, journal.end))

    assert join.mode == "snapshot"


def test_no_collector_and_no_snapshot_is_n_a_without_error(tmp_path: Path) -> None:
    journal = Journal.from_text(LOADED)
    join = LoadJoin(journal, CollectorCsv(tmp_path / "missing").rows(journal.begin, journal.end))

    assert join.mode == "none"
    assert join.cells("long") == ["n/a"] * 4


def make_history(root: Path) -> None:
    for run_id, text in [(RUN_A, NORMAL), (RUN_B, NESTED)]:
        directory = root / "demo" / run_id
        directory.mkdir(parents=True)
        (directory / "journal.csv").write_text(text, encoding="utf-8")
    other = root / "other" / "20261207T000000Z-other"
    other.mkdir(parents=True)
    (other / "journal.csv").write_text(GAP, encoding="utf-8")


def snapshot_of(root: Path) -> dict[str, tuple[int, bytes]]:
    return {str(p): (p.stat().st_mtime_ns, p.read_bytes()) for p in root.rglob("*") if p.is_file()}


def test_history_finds_by_id_latest_and_set_latest(tmp_path: Path) -> None:
    make_history(tmp_path)
    history = RunHistory(tmp_path)

    assert [r.run_id for r in history.runs()] == [RUN_A, RUN_B, "20261207T000000Z-other"]
    assert history.find(RUN_A).run_id == RUN_A
    assert history.find("latest").run_id == "20261207T000000Z-other"
    assert history.find("demo:latest").run_id == RUN_B
    assert history.find(str(tmp_path / "demo" / RUN_A)).run_id == RUN_A
    assert history.find(str(tmp_path / "demo" / RUN_A / "journal.csv")).run_id == RUN_A
    with pytest.raises(RunNotFoundError):
        history.find("nope")


class NoGitHub:
    def get(self, path: str) -> str:
        raise AssertionError(f"unexpected GitHub query {path}")


def test_history_is_read_only(tmp_path: Path) -> None:
    make_history(tmp_path)
    before = snapshot_of(tmp_path)
    history = RunHistory(tmp_path)

    history.runs()
    history.find("latest")
    Application(history, CollectorCsv(tmp_path / "none"), io.StringIO(), io.StringIO(), NoGitHub()).run(
        ["list"]
    )
    Application(history, CollectorCsv(tmp_path / "none"), io.StringIO(), io.StringIO(), NoGitHub()).run(
        [RUN_A, "--load"]
    )

    assert snapshot_of(tmp_path) == before
    public = [name for name in dir(RunHistory) if not name.startswith("_")]
    assert public == ["find", "runs"]


def run_cli(tmp_path: Path, argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = Application(RunHistory(tmp_path), CollectorCsv(tmp_path / "collector"), out, err, NoGitHub()).run(
        argv
    )
    return code, out.getvalue(), err.getvalue()


def test_cli_list_report_compare_and_load(tmp_path: Path) -> None:
    make_history(tmp_path)

    code, listing, _ = run_cli(tmp_path, ["list"])
    assert code == 0 and RUN_A in listing
    code, report, _ = run_cli(tmp_path, [RUN_A])
    assert code == 0 and "build" in report
    code, comparison, _ = run_cli(tmp_path, [RUN_A, "--compare", RUN_B])
    assert code == 0 and "diff" in comparison
    code, loaded, _ = run_cli(tmp_path, [RUN_A, "--load"])
    assert code == 0 and "n/a" in loaded


def test_cli_unknown_run_is_an_error_exit(tmp_path: Path) -> None:
    code, _, err = run_cli(tmp_path, ["nope"])

    assert code == 1
    assert "nope" in err
