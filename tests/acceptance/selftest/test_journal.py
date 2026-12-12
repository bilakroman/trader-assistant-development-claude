"""The journal of named blocks (journal.sh, journal-blocks.txt; TD-7, AC-I6-01 .. 03, NC-I6-01, 02).

journal.sh runs through bash in a temporary directory; both runners run on a copy of the suite
with a stand-in for docker (no Docker, no stack).
"""

from __future__ import annotations

import csv
import os
import re
import shutil
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import pytest

HEADER = ["time", "run", "set", "block", "event", "result"]
TIME_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")
SNAPSHOT_PATTERN = re.compile(r"^load1=\d+(\.\d+)? mem_available_kib=\d+$")
SCENARIO_PREFIXES = ("config-change", "restart", "failure", "operation")
OPERATION_PATTERN = re.compile(r"^\s*(?:SET_OPS)?\[([a-z0-9-]+)\]=", re.MULTILINE)
STAGE_MAP_PATTERN = re.compile(r"declare -A JOURNAL_STAGE_BLOCKS=\((.*?)\)", re.DOTALL)
STAGE_PAIR_PATTERN = re.compile(r"\[([a-z-]+)\]=([a-z:-]+)")
LITERAL_BEGIN_PATTERN = re.compile(r"journal_begin ([a-z][a-z:-]*)\b")
BUILT_IN_OPERATIONS = ("collect-containers",)
CHECK_LINE_PATTERN = re.compile(r"^(PASS|FAIL|SKIP)\s")
TOTAL_LINE_PATTERN = re.compile(r"^total: \d+ min \d+ s$")
SET_COLUMN = 23
RESULT_COLUMN_END = 64
RUN = "20261206T120000Z-unit"
SET = "unit"
# A stand-in for docker: every Compose call fails (the set runner stops at its build), anything else succeeds.
DOCKER_STAND_IN = '#!/bin/sh\nif [ "$1" = compose ]; then exit 1; fi\nexit 0\n'
# A stand-in for docker whose `compose up` runs until it is stopped (it records its pid); `compose down`
# records whether that process still ran; every other call succeeds without output (an empty project).
DOCKER_HANGING_UP = """#!/bin/sh
[ "$1" = compose ] || exit 0
for argument in "$@"; do
  case "$argument" in
    up) echo $$ >"$STAND_IN_DIR/up.pid"; exec sleep 60 ;;
    down)
      state=$(cut -d' ' -f3 "/proc/$(cat "$STAND_IN_DIR/up.pid")/stat" 2>/dev/null)
      if [ -n "$state" ] && [ "$state" != Z ]; then echo "down up=running"; else echo "down up=ended"; fi \
        >>"$STAND_IN_DIR/down.log"
      exit 0 ;;
  esac
done
exit 0
"""
MAKE_STAND_IN = "#!/bin/sh\nexit 0\n"
INTERRUPTED_EXIT = 130
START_WAIT_S = 30
RUN_WAIT_S = 60
POLL_S = 0.1
SUITE_FILES = ("run-set.sh", "run-sets.sh", "journal.sh", "journal-blocks.txt")
SAMPLE_SET = "strategy-outcomes"
SECRETS_HELPER = "tools/stack/secrets-root.sh"


@dataclass(frozen=True)
class JournalRow:
    """One row of a journal."""

    time: str
    run: str
    set: str
    block: str
    event: str
    result: str


class JournalFile:
    """A journal CSV read back."""

    def __init__(self, path: Path) -> None:
        """Read the journal at path."""
        with path.open(encoding="utf-8", newline="") as handle:
            self.lines = list(csv.reader(handle))

    def rows(self) -> list[JournalRow]:
        """The rows after the header."""
        return [JournalRow(*line) for line in self.lines[1:]]

    def events(self, *kinds: str) -> list[tuple[str, str, str]]:
        """(block, event, result) of the rows of these events."""
        return [(row.block, row.event, row.result) for row in self.rows() if row.event in kinds]

    def unpaired(self) -> list[str]:
        """Blocks with a begin and no end (an end closes the latest open block of its name)."""
        open_blocks: list[str] = []
        for row in self.rows():
            if row.event == "begin":
                open_blocks.append(row.block)
            elif row.event == "end" and row.block in open_blocks:
                del open_blocks[len(open_blocks) - 1 - open_blocks[::-1].index(row.block)]
        return open_blocks


class JournalShell:
    """journal.sh sourced into a bash script in a temporary directory."""

    def __init__(self, suite_dir: Path, work: Path) -> None:
        """Use journal.sh of suite_dir; files go to work."""
        self.journal = work / "journal.csv"
        self.errors = work / "journal.log"
        self.monitor = work / "monitor"
        self.monitor.mkdir(exist_ok=True)
        self._script = suite_dir / "journal.sh"

    def run(self, commands: str, journal: Path | None = None) -> subprocess.CompletedProcess[str]:
        """Source journal.sh, start a journal (default: self.journal) and run the commands under `set -u`."""
        target = journal or self.journal
        script = (
            f"set -u\nsource '{self._script}'\n"
            f"journal_init '{target}' '{RUN}' '{SET}' '{self.errors}'\n{commands}\necho continued\n"
        )
        environment = {**os.environ, "LOAD_MONITOR_DIR": str(self.monitor)}
        return subprocess.run(["bash", "-c", script], env=environment, capture_output=True, text=True)

    def fresh_collector(self) -> None:
        """A collector CSV written just now."""
        (self.monitor / "load-2026-12-06-i6.csv").write_text("time,load1\n", encoding="utf-8")


def _secrets_of_tree(repository: Path, root: Path) -> None:
    """Make the tree a git repository with the helper that finds its secrets/ (the runner puts them there)."""
    (root / "tools" / "stack").mkdir(parents=True)
    shutil.copy2(repository / SECRETS_HELPER, root / SECRETS_HELPER)
    subprocess.run(["git", "init", "-q", str(root)], check=True)


class SuiteCopy:
    """The runner files and one set in a temporary tree, with a stand-in for docker on PATH."""

    def __init__(self, suite_dir: Path, root: Path, docker_stand_in: str = DOCKER_STAND_IN) -> None:
        """Copy the runner of suite_dir into root/tests/acceptance; docker_stand_in is the `docker` script."""
        self.suite = root / "tests" / "acceptance"
        (self.suite / "sets").mkdir(parents=True)
        for name in SUITE_FILES:
            shutil.copy2(suite_dir / name, self.suite / name)
        shutil.copytree(suite_dir / "sets" / SAMPLE_SET, self.suite / "sets" / SAMPLE_SET)
        _secrets_of_tree(suite_dir.parents[1], root)
        self.history = root / "history"
        self._bin = root / "bin"
        self._bin.mkdir()
        for name, text in (("docker", docker_stand_in), ("make", MAKE_STAND_IN)):
            stand_in = self._bin / name
            stand_in.write_text(text, encoding="utf-8")
            stand_in.chmod(0o755)
        self._monitor = root / "monitor"
        self._monitor.mkdir()
        self.stand_in_dir = root

    def run(self, script: str, *arguments: str) -> subprocess.CompletedProcess[str]:
        """Run a script of the copy."""
        return subprocess.run(
            ["bash", str(self.suite / script), *arguments],
            env=self._environment(),
            capture_output=True,
            text=True,
        )

    def start(self, script: str, *arguments: str) -> subprocess.Popen[str]:
        """Start a script of the copy without waiting for it."""
        return subprocess.Popen(
            ["bash", str(self.suite / script), *arguments],
            env=self._environment(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def _environment(self) -> dict[str, str]:
        return {
            **os.environ,
            "PATH": f"{self._bin}:{os.environ['PATH']}",
            "RUN_HISTORY_DIR": str(self.history),
            "LOAD_MONITOR_DIR": str(self._monitor),
            "STAND_IN_DIR": str(self.stand_in_dir),
        }

    def run_dir(self) -> Path:
        """The run directory of the sample set."""
        return self.suite / ".runs" / SAMPLE_SET


class SummaryLabels:
    """The labels of the lines of a summary.txt, in order, without the lines of the single checks."""

    @staticmethod
    def of(text: str) -> list[str]:
        """Label = the text before the first colon."""
        return [line.split(":", 1)[0] for line in text.splitlines() if not CHECK_LINE_PATTERN.match(line)]


class BlockNames:
    """The names of journal-blocks.txt."""

    def __init__(self, path: Path) -> None:
        """Read the names of path."""
        lines = path.read_text(encoding="utf-8").splitlines()
        self.names = [line.split()[0] for line in lines if line.strip() and not line.startswith("#")]


@pytest.fixture
def shell(suite_dir: Path, tmp_path: Path) -> JournalShell:
    """journal.sh in a temporary directory without a collector."""
    return JournalShell(suite_dir, tmp_path)


@pytest.mark.kind("tool")
def test_rows_have_the_columns_and_one_header(shell: JournalShell) -> None:
    """Begin, end and check rows carry run, set and a UTC time; a second init writes no second header."""
    result = shell.run(
        f"journal_begin image-build\njournal_end image-build ok\njournal_check t1 pass\n"
        f"journal_init '{shell.journal}' '{RUN}' '{SET}' '{shell.errors}'"
    )

    assert result.returncode == 0, result.stderr
    journal = JournalFile(shell.journal)
    assert journal.lines[0] == HEADER
    assert [line for line in journal.lines if line == HEADER] == [HEADER]
    assert journal.events("begin", "end", "check") == [
        ("image-build", "begin", ""),
        ("image-build", "end", "ok"),
        ("t1", "check", "pass"),
    ]
    for row in journal.rows():
        assert TIME_PATTERN.match(row.time), row
        assert (row.run, row.set) == (RUN, SET)


@pytest.mark.kind("tool")
def test_blocks_nest_and_close_open_ends_innermost_first(shell: JournalShell) -> None:
    """journal_close_open ends every open block, innermost first, with its result; closed ones stay closed."""
    result = shell.run(
        "journal_begin checks:main\njournal_begin failure:stop-outcomes-worker\n"
        "journal_end failure:stop-outcomes-worker ok\njournal_begin restart:start-outcomes-worker\n"
        "journal_close_open interrupted"
    )

    assert result.returncode == 0, result.stderr
    journal = JournalFile(shell.journal)
    assert journal.events("end")[-2:] == [
        ("restart:start-outcomes-worker", "end", "interrupted"),
        ("checks:main", "end", "interrupted"),
    ]
    assert journal.unpaired() == []


@pytest.mark.kind("tool")
def test_close_open_sees_the_blocks_of_a_background_job(shell: JournalShell) -> None:
    """A block begun in a background job of the runner (the bridge loop) is closed by the runner."""
    result = shell.run(
        "journal_begin checks:main\n(journal_begin failure:stop-outcomes-worker) &\nwait\n"
        "journal_close_open failed"
    )

    assert result.returncode == 0, result.stderr
    journal = JournalFile(shell.journal)
    assert journal.events("end") == [
        ("failure:stop-outcomes-worker", "end", "failed"),
        ("checks:main", "end", "failed"),
    ]


@pytest.mark.kind("tool")
def test_an_unwritable_journal_never_stops_the_run(shell: JournalShell, tmp_path: Path) -> None:
    """Every function returns 0 when the journal cannot be written; the error goes to the error log."""
    missing = tmp_path / "missing" / "journal.csv"
    result = shell.run(
        "set -e\njournal_begin start\njournal_end start ok\njournal_check t1 pass\n"
        "journal_close_open failed\n"
        "journal_snapshot\njournal_checks /nonexistent\njournal_durations /nonexistent/d.txt",
        journal=missing,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "continued"
    assert not missing.exists()
    assert "cannot write" in shell.errors.read_text(encoding="utf-8")


@pytest.mark.kind("tool")
def test_snapshots_at_the_boundaries_without_a_collector(shell: JournalShell) -> None:
    """Without a fresh collector CSV each begin and end is followed by a snapshot (load1, MemAvailable)."""
    result = shell.run("journal_begin start\njournal_end start ok")

    assert result.returncode == 0, result.stderr
    snapshots = JournalFile(shell.journal).events("snapshot")
    assert len(snapshots) == 2
    for block, _, value in snapshots:
        assert block == "host"
        assert SNAPSHOT_PATTERN.match(value), value


@pytest.mark.kind("tool")
def test_no_snapshot_while_the_collector_writes(shell: JournalShell) -> None:
    """A collector CSV newer than 60 s means no snapshot rows."""
    shell.fresh_collector()

    result = shell.run("journal_begin start\njournal_end start ok")

    assert result.returncode == 0, result.stderr
    assert JournalFile(shell.journal).events("snapshot") == []


@pytest.mark.kind("tool")
def test_an_unknown_block_name_is_warned_and_written(shell: JournalShell) -> None:
    """A name that journal-blocks.txt does not have is written with a warning on stderr."""
    result = shell.run("journal_begin no-such-block\njournal_end no-such-block ok")

    assert result.returncode == 0, result.stderr
    assert "unknown block name 'no-such-block'" in result.stderr
    assert ("no-such-block", "begin", "") in JournalFile(shell.journal).events("begin")


@pytest.mark.kind("tool")
def test_check_rows_from_checks_txt_and_durations_from_pytest_logs(
    shell: JournalShell, tmp_path: Path
) -> None:
    """checks.txt becomes check rows (skip kept); the slowest-durations section becomes durations.txt."""
    checks = tmp_path / "checks.txt"
    checks.write_text(
        "PASS  AC-I4-05   common/a.py::test_AC_I4_05_x  (0.0 s)\n"
        "FAIL  AC-I4-03   common/b.py::test_AC_I4_03_y  (1.0 s)\n"
        "SKIP  -          common/b.py::test_z  (0.0 s)\n",
        encoding="utf-8",
    )
    log = tmp_path / "pytest.log"
    log.write_text(
        "..F\n=== slowest durations ===\n1.50s call     sets/a.py::test_AC_I4_05_x\n"
        "0.00s setup    sets/a.py::test_AC_I4_05_x\n0.00s teardown sets/a.py::test_AC_I4_05_x\n"
        "1 failed, 1 passed in 2.00s\n",
        encoding="utf-8",
    )
    durations = tmp_path / "durations.txt"

    result = shell.run(
        f"journal_checks '{checks}'\njournal_durations '{durations}' '{log}' '{tmp_path}/absent.log'"
    )

    assert result.returncode == 0, result.stderr
    assert JournalFile(shell.journal).events("check") == [
        ("common/a.py::test_AC_I4_05_x", "check", "pass"),
        ("common/b.py::test_AC_I4_03_y", "check", "fail"),
        ("common/b.py::test_z", "check", "skip"),
    ]
    assert durations.read_text(encoding="utf-8").splitlines() == [
        "1.50 call sets/a.py::test_AC_I4_05_x",
        "0.00 setup sets/a.py::test_AC_I4_05_x",
        "0.00 teardown sets/a.py::test_AC_I4_05_x",
    ]


@pytest.mark.kind("tool")
def test_history_never_overwrites_a_run(shell: JournalShell, tmp_path: Path) -> None:
    """The history directory of a run is created once; a second copy to it is refused and changes nothing."""
    source = tmp_path / "summary.txt"
    source.write_text("first\n", encoding="utf-8")
    target = tmp_path / "history" / SET / RUN

    first = shell.run(f"journal_history '{target}' '{source}' && echo copied")
    source.write_text("second\n", encoding="utf-8")
    second = shell.run(f"journal_history '{target}' '{source}' || echo refused")

    assert "copied" in first.stdout
    assert "refused" in second.stdout
    assert (target / "summary.txt").read_text(encoding="utf-8") == "first\n"


@pytest.mark.kind("tool")
def test_every_block_name_of_the_runners_and_operations_is_known(suite_dir: Path) -> None:
    """The stage blocks, the literal blocks of both runners, set:<name>, every bridge operation are known."""
    names = set(BlockNames(suite_dir / "journal-blocks.txt").names)
    runner = (suite_dir / "run-set.sh").read_text(encoding="utf-8")
    sets_runner = (suite_dir / "run-sets.sh").read_text(encoding="utf-8")
    stage_map = STAGE_MAP_PATTERN.search(runner)
    assert stage_map is not None
    used = {block for _, block in STAGE_PAIR_PATTERN.findall(stage_map.group(1))}
    used |= set(LITERAL_BEGIN_PATTERN.findall(runner + sets_runner))
    known_sets = re.search(r"KNOWN_SETS=\(([^)]*)\)", runner)
    assert known_sets is not None
    used |= {f"set:{name}" for name in known_sets.group(1).split()}

    assert sorted(used - names) == []
    operations = set(BUILT_IN_OPERATIONS)
    for ops in sorted((suite_dir / "sets").glob("*/ops.sh")):
        operations |= set(OPERATION_PATTERN.findall(ops.read_text(encoding="utf-8")))
    for operation in sorted(operations):
        classes = [prefix for prefix in SCENARIO_PREFIXES if f"{prefix}:{operation}" in names]
        assert len(classes) == 1, f"{operation}: classified as {classes}"


@pytest.mark.kind("tool")
def test_summary_keeps_its_lines_and_a_failed_run_closes_its_blocks(suite_dir: Path, tmp_path: Path) -> None:
    """A run failing at its build: summary.txt with the sample's labels, a closed journal, the history."""
    copy = SuiteCopy(suite_dir, tmp_path)

    result = copy.run("run-set.sh", SAMPLE_SET)

    assert result.returncode == 1, result.stdout + result.stderr
    summary = (copy.run_dir() / "summary.txt").read_text(encoding="utf-8")
    sample = (suite_dir / "selftest" / "samples" / "summary.txt").read_text(encoding="utf-8")
    assert SummaryLabels.of(summary) == SummaryLabels.of(sample)
    journal = JournalFile(copy.run_dir() / "journal.csv")
    assert journal.unpaired() == []
    assert ("image-build", "end", "failed") in journal.events("end")
    assert journal.events("begin", "end")[-2:] == [
        ("stop-cleanup", "begin", ""),
        ("stop-cleanup", "end", "ok"),
    ]
    history = list(copy.history.glob(f"{SAMPLE_SET}/*-{SAMPLE_SET}"))
    assert len(history) == 1
    assert sorted(path.name for path in history[0].iterdir()) == [
        "durations.txt",
        "journal.csv",
        "summary.txt",
    ]
    assert f"history {history[0]}" in result.stdout


@pytest.mark.kind("tool")
def test_the_table_of_the_sets_keeps_its_form(suite_dir: Path, tmp_path: Path) -> None:
    """The table of run-sets.sh keeps the header, columns and total line of the sample; a separate journal."""
    copy = SuiteCopy(suite_dir, tmp_path)

    result = copy.run("run-sets.sh", SAMPLE_SET)

    assert result.returncode == 1, result.stdout + result.stderr
    table = (copy.suite / ".runs" / "durations.txt").read_text(encoding="utf-8").splitlines()
    sample = (
        (suite_dir / "selftest" / "samples" / "durations-table.txt").read_text(encoding="utf-8").splitlines()
    )
    assert len(table) == len(sample)
    assert table[0] == sample[0]
    for row in (table[1], sample[1]):
        assert row[SET_COLUMN - 1] == " " and row[RESULT_COLUMN_END - 1] == " ", row
        assert row[:SET_COLUMN].strip() == SAMPLE_SET, row
        assert row[SET_COLUMN:RESULT_COLUMN_END].strip() and row[RESULT_COLUMN_END:].strip(), row
    assert TOTAL_LINE_PATTERN.match(table[-1]) and TOTAL_LINE_PATTERN.match(sample[-1])
    journal = JournalFile(copy.suite / ".runs" / "journal-all.csv")
    assert journal.unpaired() == []
    assert [block for block, event, _ in journal.events("begin")] == [
        "image-build",
        "acceptance-lint",
        f"set:{SAMPLE_SET}",
    ]
    assert (f"set:{SAMPLE_SET}", "end", "failed") in journal.events("end")


class ProcessState:
    """The state of a process from /proc (no state: it has ended)."""

    @staticmethod
    def running(pid: int) -> bool:
        """True while the process exists and is not a zombie."""
        try:
            fields = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8").rsplit(")", 1)[1].split()
        except FileNotFoundError:
            return False
        return fields[0] != "Z"


@pytest.mark.kind("tool")
def test_sigint_stops_the_whole_step_before_the_removal(suite_dir: Path, tmp_path: Path) -> None:
    """SIGINT during `start`: `compose up` of the step ends before `down`; its end on the run's output."""
    copy = SuiteCopy(suite_dir, tmp_path, DOCKER_HANGING_UP)
    up_pid_file = tmp_path / "up.pid"
    runner = copy.start("run-set.sh", SAMPLE_SET)
    deadline = time.monotonic() + START_WAIT_S
    while not up_pid_file.exists() and runner.poll() is None and time.monotonic() < deadline:
        time.sleep(POLL_S)
    assert up_pid_file.exists(), "compose up was not started"
    time.sleep(POLL_S)
    up_pid = int(up_pid_file.read_text(encoding="utf-8"))

    runner.send_signal(signal.SIGINT)
    stdout, stderr = runner.communicate(timeout=RUN_WAIT_S)

    assert runner.returncode == INTERRUPTED_EXIT, stdout + stderr
    assert not ProcessState.running(up_pid)
    assert (tmp_path / "down.log").read_text(encoding="utf-8").splitlines() == ["down up=ended"]
    assert "interrupted by SIGINT during start" in stdout
    assert f"summary: tests/acceptance/.runs/{SAMPLE_SET}/summary.txt" in stdout
    journal = JournalFile(copy.run_dir() / "journal.csv")
    assert journal.unpaired() == []
    assert ("start", "end", "interrupted") in journal.events("end")
    summary = (copy.run_dir() / "summary.txt").read_text(encoding="utf-8")
    assert "interrupted by SIGINT" in summary
