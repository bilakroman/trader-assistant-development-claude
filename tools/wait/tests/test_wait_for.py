from __future__ import annotations

import io
import json
import os
import signal
import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from waitfor.cli import Application
from waitfor.host import LocalFiles, ProcProcessTable, SubprocessRunner
from waitfor.model import Outcome, Result, SettingsReader, WaitError
from waitfor.ports import CommandResult
from waitfor.processes import ProcessInfo, ProcessSnapshot
from waitfor.progress import ProgressTracker, StuckRule

WALL = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
REPOSITORY = "owner/repo"


class FakeClock:
    def __init__(self) -> None:
        self.current = 0.0
        self.sleeps = 0
        self.on_sleep: Callable[[float], None] | None = None

    def now(self) -> float:
        return self.current

    def wall(self) -> datetime:
        return WALL + timedelta(seconds=self.current)

    def sleep(self, seconds: float) -> None:
        self.current += seconds
        self.sleeps += 1
        if self.on_sleep is not None:
            self.on_sleep(self.current)


def process(
    pid: int,
    parent: int = 1,
    cpu: float = 0.0,
    state: str = "S",
    cwd: str | None = "/elsewhere",
    command: str = "sleep 100",
    io_bytes: int | None = 0,
) -> ProcessInfo:
    return ProcessInfo(pid, parent, state, cpu, io_bytes, 60.0, Path(cwd) if cwd else None, command)


class FakeTable:
    """Answers the snapshot produced by `world` for the current time of the clock."""

    def __init__(self, clock: FakeClock, world: Callable[[float], list[ProcessInfo]]) -> None:
        self._clock = clock
        self._world = world
        self.signals: list[tuple[int, int]] = []
        self.on_signal: Callable[[int, int], None] | None = None

    def snapshot(self) -> ProcessSnapshot:
        return ProcessSnapshot(self._world(self._clock.now()))

    def send(self, pid: int, signal_number: int) -> None:
        self.signals.append((pid, signal_number))
        if self.on_signal is not None:
            self.on_signal(pid, signal_number)


Answer = CommandResult | Callable[[float], CommandResult]


class FakeRunner:
    """Answers by the first word(s) of the argument vector; records the calls."""

    def __init__(self, clock: FakeClock, answers: Mapping[str, Answer]) -> None:
        self._clock = clock
        self._answers = answers
        self.calls: list[list[str]] = []

    def run(self, arguments: list[str], timeout_s: float) -> CommandResult:
        self.calls.append(arguments)
        key = " ".join(arguments)
        for prefix, answer in self._answers.items():
            if key.startswith(prefix):
                return answer(self._clock.now()) if callable(answer) else answer
        return CommandResult(127, "", f"{arguments[0]}: not found")


class FakeFiles:
    def __init__(self, clock: FakeClock) -> None:
        self._clock = clock
        self.existing: Callable[[float], bool] = lambda now: False
        self.log_size: Callable[[float], int | None] = lambda now: None
        self.log_lines = ["line one", "line two"]

    def exists(self, path: Path) -> bool:
        return self.existing(self._clock.now())

    def size(self, path: Path) -> int | None:
        return self.log_size(self._clock.now())

    def tail(self, path: Path, count: int) -> list[str]:
        return self.log_lines[-count:]


class FakeCgroups:
    def __init__(self, clock: FakeClock, usage: Callable[[float], tuple[int, int] | None]) -> None:
        self._clock = clock
        self._usage = usage

    def usage(self, pid: int) -> tuple[int, int] | None:
        return self._usage(self._clock.now())


def ok(stdout: str) -> CommandResult:
    return CommandResult(0, stdout, "")


def run_json(status: str, conclusion: str | None, attempt: int = 1, **extra: object) -> str:
    body: dict[str, object] = {
        "status": status,
        "conclusion": conclusion,
        "run_attempt": attempt,
        "html_url": "https://example/run",
    }
    body.update(extra)
    return json.dumps(body)


def jobs_json(*jobs: tuple[str, str, str | None, list[tuple[str, str, str | None]]]) -> str:
    return json.dumps(
        {
            "total_count": len(jobs),
            "jobs": [
                {
                    "name": name,
                    "status": status,
                    "conclusion": conclusion,
                    "steps": [{"name": s[0], "status": s[1], "conclusion": s[2]} for s in steps],
                }
                for name, status, conclusion, steps in jobs
            ],
        }
    )


class World:
    """Everything a test application talks to."""

    def __init__(
        self,
        processes: Callable[[float], list[ProcessInfo]] | None = None,
        answers: Mapping[str, Answer] | None = None,
        usage: Callable[[float], tuple[int, int] | None] | None = None,
        environment: Mapping[str, str] | None = None,
        own_pid: int = 500,
    ) -> None:
        self.clock = FakeClock()
        self.table = FakeTable(self.clock, processes or (lambda now: []))
        self.runner = FakeRunner(self.clock, answers or {})
        self.files = FakeFiles(self.clock)
        self.cgroups = FakeCgroups(self.clock, usage or (lambda now: None))
        self.environment = dict(environment or {})
        self.own_pid = own_pid
        self.output = io.StringIO()

    def run(self, *arguments: str) -> int:
        application = Application(
            self.clock,
            self.table,
            self.runner,
            self.files,
            self.cgroups,
            self.environment,
            self.own_pid,
            self.output,
        )
        return application.run(list(arguments))

    @property
    def lines(self) -> list[str]:
        return self.output.getvalue().splitlines()

    def result_line(self) -> str:
        return next(line for line in self.lines if "RESULT=" in line)


SCALED = {"WAIT_POLL_S": "10", "WAIT_STUCK_MIN_S": "60", "WAIT_STUCK_FACTOR": "5", "WAIT_MAX_S": "3600"}


# --- result line, settings, stuck rule -------------------------------------------------------------------


def test_result_line_format() -> None:
    result = Result(Outcome.STUCK, "pid 7", "no progress", 312.7, ("first", "second"))

    lines = result.lines()

    assert lines == [
        "wait-for: RESULT=stuck code=5 waited=312s pid 7: no progress",
        "wait-for:   first",
        "wait-for:   second",
    ]


@pytest.mark.parametrize(
    ("outcome", "label", "code"),
    [
        (Outcome.DONE, "done", 0),
        (Outcome.FAILED, "failed", 10),
        (Outcome.ERROR, "error", 1),
        (Outcome.STUCK, "stuck", 5),
        (Outcome.TIMEOUT, "timeout", 3),
        (Outcome.LEFTOVERS, "leftovers", 6),
    ],
)
def test_outcome_labels_and_codes(outcome: Outcome, label: str, code: int) -> None:
    assert (outcome.label, outcome.code) == (label, code)


def test_settings_defaults() -> None:
    settings = SettingsReader({}).read()

    assert (settings.poll_s, settings.stuck_factor, settings.max_s) == (10.0, 5.0, 7200.0)
    assert settings.stuck_minimum(900.0) == 900.0


def test_settings_stuck_minimum_overrides_the_default_of_the_subcommand() -> None:
    settings = SettingsReader({"WAIT_STUCK_MIN_S": "2"}).read()

    assert settings.stuck_minimum(900.0) == 2.0


@pytest.mark.parametrize("value", ["abc", "0", "-1", "nan"])
def test_settings_reject_values_that_are_not_positive_numbers(value: str) -> None:
    with pytest.raises(WaitError, match="WAIT_MAX_S"):
        SettingsReader({"WAIT_MAX_S": value}).read()


def test_stuck_rule_uses_the_larger_of_minimum_and_factor_times_gap() -> None:
    rule = StuckRule(minimum_s=300.0, factor=5.0)

    assert rule.limit_s(10.0) == 300.0
    assert rule.limit_s(100.0) == 500.0


def test_tracker_gap_factor_adapts() -> None:
    tracker = ProgressTracker(StuckRule(60.0, 5.0), 0.0, ("a",))
    tracker.observe(100.0, ("b",))

    assert not tracker.is_stuck(100.0 + 499.0)
    assert tracker.is_stuck(100.0 + 500.0)


def test_tracker_same_signature_is_not_a_change() -> None:
    tracker = ProgressTracker(StuckRule(60.0, 5.0), 0.0, ("a",))
    tracker.observe(50.0, ("a",))

    assert tracker.is_stuck(60.0)


# --- pid ---------------------------------------------------------------------------------------------------


def test_pid_done_when_the_process_ends() -> None:
    world = World(lambda now: [process(42, cpu=now)] if now < 30 else [], environment=SCALED)

    code = world.run("pid", "42")

    assert code == 0
    assert world.lines[0].startswith("wait-for: waiting for pid 42 (poll 10 s")
    assert world.result_line() == "wait-for: RESULT=done code=0 waited=30s pid 42: the process ended"
    assert len(world.lines) == 2


def test_pid_done_when_the_process_is_a_zombie() -> None:
    world = World(lambda now: [process(42, cpu=now, state="Z" if now >= 20 else "S")], environment=SCALED)

    assert world.run("pid", "42") == 0


def test_pid_error_when_the_process_does_not_exist_at_the_start() -> None:
    world = World(lambda now: [], environment=SCALED)

    assert world.run("pid", "42") == 1
    assert "RESULT=error code=1" in world.result_line()
    assert world.clock.sleeps == 0


def test_pid_stuck_names_the_process_tree_and_the_log() -> None:
    world = World(
        lambda now: [process(42, cpu=1.5, command="sleep 1000"), process(43, parent=42, command="child")],
        environment=SCALED,
    )
    world.files.log_size = lambda now: 10

    code = world.run("pid", "42", "--log", "/tmp/work.log")

    assert code == 5
    assert world.result_line().startswith("wait-for: RESULT=stuck code=5 waited=60s pid 42: no progress")
    text = "\n".join(world.lines)
    assert "last change at 2026-12-05T12:00:00+00:00" in text
    assert "pid 42 S cpu 1.5s age 60s: sleep 1000" in text
    assert "    pid 43 S cpu 0.0s" in text
    assert "last lines of /tmp/work.log:" in text and "| line two" in text


def test_pid_never_stuck_while_the_tree_works() -> None:
    world = World(lambda now: [process(42, cpu=now / 100)] if now < 3000 else [], environment=SCALED)

    assert world.run("pid", "42") == 0
    assert world.clock.current == 3000


def test_pid_child_activity_is_progress() -> None:
    world = World(
        lambda now: [process(42), process(44, parent=42, io_bytes=int(now))] if now < 600 else [],
        environment=SCALED,
    )

    assert world.run("pid", "42") == 0


def test_pid_log_growth_is_progress() -> None:
    world = World(lambda now: [process(42)] if now < 600 else [], environment=SCALED)
    world.files.log_size = lambda now: int(now)

    assert world.run("pid", "42", "--log", "/tmp/work.log") == 0


def test_pid_timeout_after_the_safety_time() -> None:
    environment = dict(SCALED, WAIT_MAX_S="100")
    world = World(lambda now: [process(42, cpu=now)], environment=environment)

    code = world.run("pid", "42")

    assert code == 3
    assert world.result_line().startswith("wait-for: RESULT=timeout code=3 waited=100s pid 42")


# --- file --------------------------------------------------------------------------------------------------


def test_file_done_when_it_exists() -> None:
    world = World(environment=SCALED)
    world.files.existing = lambda now: now >= 40

    assert world.run("file", "/tmp/flag") == 0
    assert "RESULT=done code=0 waited=40s file /tmp/flag: the file exists" in world.result_line()


def test_file_stuck_without_progress() -> None:
    world = World(environment=SCALED)

    assert world.run("file", "/tmp/flag") == 5
    assert "/tmp/flag does not exist" in "\n".join(world.lines)


def test_file_with_growing_log_ends_by_timeout() -> None:
    world = World(environment=dict(SCALED, WAIT_MAX_S="500"))
    world.files.log_size = lambda now: int(now)

    assert world.run("file", "/tmp/flag", "--log", "/tmp/work.log") == 3


# --- probe -------------------------------------------------------------------------------------------------


def probe_world(answer: Answer, environment: Mapping[str, str] = SCALED) -> World:
    return World(answers={"check": answer}, environment=environment)


def test_probe_exit_0_is_done() -> None:
    world = probe_world(CommandResult(0, "", ""))

    assert world.run("probe", "--", "check", "x") == 0
    assert world.runner.calls == [["check", "x"]]


def test_probe_exit_10_is_not_yet() -> None:
    world = probe_world(lambda now: CommandResult(0 if now >= 30 else 10, "", ""))

    assert world.run("probe", "--", "check") == 0
    assert world.clock.current == 30


@pytest.mark.parametrize("code", [1, 2, 127])
def test_probe_other_exit_codes_end_the_wait_at_once_with_error(code: int) -> None:
    world = probe_world(CommandResult(code, "", "boom"))

    assert world.run("probe", "--", "check") == 1
    assert f"the probe exited with {code}" in world.result_line()
    assert world.clock.sleeps == 0


def test_probe_missing_program_is_an_error() -> None:
    world = World(environment=SCALED)

    assert world.run("probe", "--", "nosuchprogram") == 1
    assert "exited with 127" in world.result_line()


def test_probe_error_after_not_yet_ends_the_wait() -> None:
    world = probe_world(lambda now: CommandResult(10 if now < 20 else 1, "", "broken"))

    assert world.run("probe", "--", "check") == 1
    assert "broken" in world.result_line()


def test_probe_stuck_when_output_is_not_progress() -> None:
    world = probe_world(lambda now: CommandResult(10, f"{now}", ""))

    assert world.run("probe", "--", "check") == 5
    assert "last output of the probe:" in "\n".join(world.lines)


def test_probe_output_is_progress_when_asked() -> None:
    world = probe_world(lambda now: CommandResult(10 if now < 1000 else 0, f"{now}", ""))

    assert world.run("probe", "--progress-from-output", "--", "check") == 0


def test_probe_long_wait_with_changing_signature_is_never_stuck() -> None:
    environment = dict(SCALED, WAIT_MAX_S="100000")
    world = probe_world(lambda now: CommandResult(10 if now < 50000 else 0, f"{now}", ""), environment)

    assert world.run("probe", "--progress-from-output", "--", "check") == 0
    assert world.clock.current == 50000


def test_probe_timeout() -> None:
    world = probe_world(lambda now: CommandResult(10, f"{now}", ""), dict(SCALED, WAIT_MAX_S="200"))

    assert world.run("probe", "--progress-from-output", "--", "check") == 3


def test_probe_without_command_is_an_error() -> None:
    world = World(environment=SCALED)

    assert world.run("probe", "--") == 1


# --- ci-run ------------------------------------------------------------------------------------------------

RUN = f"gh api repos/{REPOSITORY}/actions/runs/77"
JOBS = f"{RUN}/jobs"
GH = {"GH_REPO": REPOSITORY}


def ci_world(run: Answer, jobs: Answer, environment: Mapping[str, str] | None = None) -> World:
    return World(answers={JOBS: jobs, RUN: run}, environment=dict(GH, **(environment or SCALED)))


def test_ci_run_done_on_success() -> None:
    world = ci_world(
        ok(run_json("completed", "success")), ok(jobs_json(("build", "completed", "success", [])))
    )

    assert world.run("ci-run", "77") == 0
    assert (
        "RESULT=done code=0 waited=0s ci-run 77: attempt 1 completed, conclusion success"
        in world.result_line()
    )


def test_ci_run_failed_names_the_failing_jobs() -> None:
    jobs = jobs_json(
        ("lint", "completed", "success", []),
        ("test", "completed", "failure", [("Run tests", "completed", "failure")]),
    )
    world = ci_world(ok(run_json("completed", "failure")), ok(jobs))

    assert world.run("ci-run", "77") == 10
    assert "RESULT=failed code=10" in world.result_line()
    assert "job 'test': completed/failure, failed steps: 'Run tests'" in "\n".join(world.lines)


def test_ci_run_cancelled_is_failed() -> None:
    world = ci_world(ok(run_json("completed", "cancelled")), ok(jobs_json()))

    assert world.run("ci-run", "77") == 10


def test_ci_run_waits_while_steps_move() -> None:
    def jobs(now: float) -> CommandResult:
        step = "completed" if now >= 1000 else "in_progress"
        return ok(jobs_json(("build", "in_progress", None, [(f"step {int(now) // 100}", step, None)])))

    def run(now: float) -> CommandResult:
        return ok(run_json("completed", "success") if now >= 2000 else run_json("in_progress", None))

    world = ci_world(run, jobs, {"WAIT_POLL_S": "10"})

    assert world.run("ci-run", "77") == 0
    assert world.clock.current == 2000


def test_ci_run_stuck_default_minimum_is_900_seconds() -> None:
    world = ci_world(ok(run_json("queued", None)), ok(jobs_json()), {"WAIT_POLL_S": "10"})

    assert world.run("ci-run", "77") == 5
    assert "waited=900s" in world.result_line()
    assert "max(900 s, 5 x longest gap)" in world.lines[0]


def test_ci_run_timeout() -> None:
    def jobs(now: float) -> CommandResult:
        return ok(jobs_json(("build", "in_progress", None, [(f"step {now}", "in_progress", None)])))

    world = ci_world(ok(run_json("in_progress", None)), jobs, dict(SCALED, WAIT_MAX_S="300"))

    assert world.run("ci-run", "77") == 3


def test_ci_run_answer_without_the_field_is_an_error() -> None:
    body = json.dumps({"status": "completed", "conclusion": "success", "html_url": "u"})
    world = ci_world(ok(body), ok(jobs_json()))

    assert world.run("ci-run", "77") == 1
    assert "the answer has no field 'run_attempt'" in world.result_line()
    assert world.clock.sleeps == 0


def test_ci_run_job_without_steps_field_is_an_error() -> None:
    jobs = json.dumps({"jobs": [{"name": "a", "status": "queued", "conclusion": None}]})
    world = ci_world(ok(run_json("queued", None)), ok(jobs))

    assert world.run("ci-run", "77") == 1
    assert "no field 'steps'" in world.result_line()


def test_ci_run_unreadable_answer_is_an_error() -> None:
    world = ci_world(ok("<html>"), ok(jobs_json()))

    assert world.run("ci-run", "77") == 1
    assert "unreadable answer" in world.result_line()


def test_ci_run_that_does_not_exist_is_an_error() -> None:
    world = ci_world(CommandResult(1, "", "gh: Not Found (HTTP 404)"), ok(jobs_json()))

    assert world.run("ci-run", "77") == 1
    assert "gh: Not Found (HTTP 404)" in world.result_line()


def test_ci_run_attempt_reads_the_attempt() -> None:
    attempt_path = f"{RUN}/attempts/2"
    world = World(
        answers={
            f"{attempt_path}/jobs": ok(jobs_json()),
            attempt_path: ok(run_json("completed", "success", attempt=2)),
        },
        environment=dict(GH, **SCALED),
    )

    assert world.run("ci-run", "77", "--attempt", "2") == 0
    assert world.runner.calls[0] == attempt_path.split(" ", 2)
    assert world.runner.calls[1] == f"{attempt_path}/jobs?per_page=100".split(" ", 2)


@pytest.mark.parametrize(
    "remote",
    [
        "git@github.com:owner/repo.git\n",
        "https://github.com/owner/repo.git\n",
        "https://github.com/owner/repo\n",
    ],
)
def test_ci_run_repository_from_the_origin_remote(remote: str) -> None:
    world = World(
        answers={
            "git remote get-url origin": ok(remote),
            JOBS: ok(jobs_json()),
            RUN: ok(run_json("completed", "success")),
        },
        environment=SCALED,
    )

    assert world.run("ci-run", "77") == 0


def test_ci_run_without_repository_is_an_error() -> None:
    world = World(
        answers={"git remote": CommandResult(2, "", "fatal: not a git repository")}, environment=SCALED
    )

    assert world.run("ci-run", "77") == 1
    assert "no GH_REPO and no origin remote" in world.result_line()


def test_ci_run_invalid_gh_repo_is_an_error() -> None:
    world = World(environment={"GH_REPO": "not a repo"})

    assert world.run("ci-run", "77") == 1


API = f"gh api repos/{REPOSITORY}"
SHA = "a1b2c3d" + "0" * 33
RUNS = f"{API}/actions/workflows/ci.yaml/runs?head_sha={SHA}"


def runs_json(*ids: int) -> str:
    return json.dumps({"total_count": len(ids), "workflow_runs": [{"id": run_id} for run_id in ids]})


def commit_world(listed: Answer, run: Answer, jobs: Answer | None = None) -> World:
    answers: dict[str, Answer] = {
        f"{API}/commits/a1b2c3d": ok(json.dumps({"sha": SHA})),
        f"{API}/pulls/12": ok(json.dumps({"head": {"sha": SHA}})),
        RUNS: listed,
        JOBS: jobs or ok(jobs_json()),
        RUN: run,
    }
    return World(answers=answers, environment=dict(GH, **SCALED))


def requested(world: World) -> list[str]:
    return [" ".join(call) for call in world.runner.calls]


def test_ci_run_by_commit_waits_for_a_run_that_appears_late() -> None:
    world = commit_world(
        lambda now: ok(runs_json() if now < 30 else runs_json(77)),
        lambda now: ok(run_json("in_progress", None) if now < 50 else run_json("completed", "success")),
    )

    code = world.run("ci-run", "--commit", "a1b2c3d")

    assert code == 0
    assert world.lines[0].startswith("wait-for: waiting for ci-run commit a1b2c3d (poll 10 s")
    assert world.result_line() == (
        "wait-for: RESULT=done code=0 waited=50s ci-run commit a1b2c3d run 77: "
        "attempt 1 completed, conclusion success, https://example/run"
    )


def test_ci_run_by_commit_takes_the_newest_run_of_any_event() -> None:
    world = commit_world(ok(runs_json(50, 77, 60)), ok(run_json("completed", "success")))

    assert world.run("ci-run", "--commit", "a1b2c3d") == 0
    assert "commit a1b2c3d run 77:" in world.result_line()
    assert RUNS in requested(world)


def test_ci_run_by_pull_request_waits_for_the_pull_request_run_of_its_head() -> None:
    world = commit_world(ok(runs_json(77)), ok(run_json("completed", "success")))

    code = world.run("ci-run", "--pr", "12")

    assert code == 0
    assert f"{API}/pulls/12" in requested(world)
    assert f"{RUNS}&event=pull_request" in requested(world)
    assert "ci-run pr 12 (commit a1b2c3d) run 77: " in world.result_line()


def test_ci_run_by_pull_request_failure_names_jobs_steps_and_the_link() -> None:
    steps: list[tuple[str, str, str | None]] = [
        ("Lint", "completed", "success"),
        ("Test", "completed", "failure"),
        ("Audit", "completed", "skipped"),
    ]
    jobs = jobs_json(("checks", "completed", "failure", steps), ("images", "completed", "success", []))
    world = commit_world(ok(runs_json(77)), ok(run_json("completed", "failure")), ok(jobs))

    code = world.run("ci-run", "--pr", "12")

    assert code == 10
    assert "https://example/run" in world.result_line()
    assert world.lines[2:] == ["wait-for:   job 'checks': completed/failure, failed steps: 'Test'"]


def test_ci_run_that_never_appears_is_stuck_and_says_so() -> None:
    world = commit_world(ok(runs_json()), ok(run_json("queued", None)))

    code = world.run("ci-run", "--commit", "a1b2c3d")

    assert code == 5
    assert any(f"no run of ci.yaml for commit {SHA}" in line for line in world.lines)


@pytest.mark.parametrize("option", [("--commit", "a1b2c3d"), ("--pr", "12")])
def test_ci_run_unknown_commit_or_pull_request_is_an_error(option: tuple[str, str]) -> None:
    world = World(answers={API: CommandResult(1, "", "gh: Not Found (HTTP 404)")}, environment=GH)

    assert world.run("ci-run", *option) == 1
    assert "gh: Not Found (HTTP 404)" in world.result_line()


@pytest.mark.parametrize(
    "arguments",
    [
        (),
        ("77", "--pr", "12"),
        ("--commit", "a1b2c3d", "--pr", "12"),
        ("--commit", "main"),
        ("--pr", "0"),
        ("--pr", "12", "--attempt", "2"),
    ],
)
def test_ci_run_bad_arguments(arguments: tuple[str, ...]) -> None:
    world = World(environment=GH)

    assert world.run("ci-run", *arguments) == 1
    assert "bad arguments" in world.result_line()


# --- container ---------------------------------------------------------------------------------------------

INSPECT = "docker inspect --type container"


def state(status: str, exit_code: int = 0, pid: int = 900) -> CommandResult:
    return ok(
        json.dumps({"Status": status, "ExitCode": exit_code, "Pid": pid, "Running": status == "running"})
    )


def test_container_done_on_exit_code_0() -> None:
    world = World(
        answers={INSPECT: lambda now: state("exited" if now >= 50 else "running")},
        usage=lambda now: (int(now), 0),
        environment=SCALED,
    )

    assert world.run("container", "worker") == 0
    assert "the container exited with exit code 0" in world.result_line()


def test_container_failed_on_other_exit_code() -> None:
    world = World(answers={INSPECT: state("exited", 3)}, environment=SCALED)

    assert world.run("container", "worker") == 10
    assert "RESULT=failed code=10" in world.result_line()


def test_container_that_does_not_exist_is_an_error() -> None:
    world = World(
        answers={INSPECT: CommandResult(1, "", "Error: No such container: worker")}, environment=SCALED
    )

    assert world.run("container", "worker") == 1
    assert "No such container" in world.result_line()


def test_container_answer_without_the_field_is_an_error() -> None:
    world = World(answers={INSPECT: ok(json.dumps({"Status": "running", "Pid": 1}))}, environment=SCALED)

    assert world.run("container", "worker") == 1
    assert "no field 'ExitCode'" in world.result_line()


def test_container_stuck_without_cpu_or_io() -> None:
    world = World(
        answers={INSPECT: state("running")},
        processes=lambda now: [process(900, command="java -jar app.jar")],
        usage=lambda now: (100, 200),
        environment=SCALED,
    )

    assert world.run("container", "worker") == 5
    assert "java -jar app.jar" in "\n".join(world.lines)


def test_container_cgroup_usage_is_progress() -> None:
    world = World(
        answers={INSPECT: lambda now: state("exited" if now >= 1000 else "running")},
        usage=lambda now: (100, int(now)),
        environment=SCALED,
    )

    assert world.run("container", "worker") == 0


def test_container_falls_back_to_the_process_tree() -> None:
    world = World(
        answers={INSPECT: lambda now: state("exited" if now >= 1000 else "running")},
        processes=lambda now: [process(900, cpu=now)],
        environment=SCALED,
    )

    assert world.run("container", "worker") == 0


def test_container_timeout() -> None:
    world = World(
        answers={INSPECT: state("running")},
        usage=lambda now: (int(now), 0),
        environment=dict(SCALED, WAIT_MAX_S="90"),
    )

    assert world.run("container", "worker") == 3


# --- sweep -------------------------------------------------------------------------------------------------


def sweep_processes(directory: Path) -> list[ProcessInfo]:
    inside = str(directory)
    return [
        process(1, parent=0, command="init"),
        process(100, parent=1, cwd=inside, command="claude"),  # ancestor of the tool
        process(200, parent=100, cwd=f"{inside}/sub", command="sh -c make"),  # ancestor of the tool
        process(500, parent=200, cwd=inside, command="python3 -m waitfor sweep"),  # the tool itself
        process(300, parent=1, cwd=f"{inside}/deep/er", command="sleep 900"),
        process(301, parent=1, cwd=inside, command="until true; do sleep 15; done", state="Z"),
        process(400, parent=1, cwd="/other", command=f"grep {inside}"),  # names the directory, runs elsewhere
        process(401, parent=1, cwd=f"{inside}-sibling", command="sleep 1"),
    ]


def test_sweep_lists_by_working_directory_never_the_tool_or_its_ancestors(tmp_path: Path) -> None:
    world = World(lambda now: sweep_processes(tmp_path))

    code = world.run("sweep", str(tmp_path))

    assert code == 6
    assert world.result_line().startswith(
        f"wait-for: RESULT=leftovers code=6 sweep {tmp_path}: 1 processes left"
    )
    listed = [line for line in world.lines if line.startswith("wait-for:   pid ")]
    assert len(listed) == 1 and "pid 300 S cpu 0.0s age 60s: sleep 900" in listed[0]


def test_sweep_done_when_nothing_is_left(tmp_path: Path) -> None:
    world = World(lambda now: [process(500, cwd=str(tmp_path))])

    assert world.run("sweep", str(tmp_path)) == 0
    assert "no processes left" in world.result_line()


def test_sweep_kill_terminates_by_pid(tmp_path: Path) -> None:
    alive = {300}
    world = World(lambda now: [p for p in sweep_processes(tmp_path) if p.pid != 300 or 300 in alive])
    world.table.on_signal = lambda pid, number: alive.discard(pid)

    code = world.run("sweep", str(tmp_path), "--kill")

    assert code == 0
    assert world.table.signals == [(300, signal.SIGTERM)]
    assert "1 processes ended (1 by TERM, 0 by KILL)" in world.result_line()


def test_sweep_kill_uses_kill_after_the_grace_period(tmp_path: Path) -> None:
    alive = {300}
    world = World(lambda now: [p for p in sweep_processes(tmp_path) if p.pid != 300 or 300 in alive])
    world.table.on_signal = lambda pid, number: alive.discard(pid) if number == signal.SIGKILL else None

    assert world.run("sweep", str(tmp_path), "--kill") == 0
    assert world.table.signals == [(300, signal.SIGTERM), (300, signal.SIGKILL)]
    assert world.clock.current >= 5.0


def test_sweep_kill_reports_survivors_as_error(tmp_path: Path) -> None:
    world = World(lambda now: sweep_processes(tmp_path))

    assert world.run("sweep", str(tmp_path), "--kill") == 1
    assert "survived SIGKILL: [300]" in world.result_line()


def piped(pid: int, parent: int, directory: Path, reads: str, writes: str | None = None) -> ProcessInfo:
    """A process under `directory` that reads the pipe `reads` and writes its output to the pipe `writes`."""
    return replace(
        process(pid, parent=parent, cwd=str(directory)),
        input_pipes=frozenset({reads}),
        output_pipes=frozenset({writes} if writes else ()),
    )


def pipeline_processes(directory: Path) -> list[ProcessInfo]:
    """`sweep | sh -c 'cat | tail'` run by the shell 200, and a leftover (300) with a pipe of its own."""
    tool = replace(process(500, parent=200, cwd=str(directory)), output_pipes=frozenset({"pipe:[1]"}))
    wrapper = piped(601, 200, directory, "pipe:[1]")
    return [
        process(200, cwd=str(directory), command="bash"),
        tool,
        wrapper,
        piped(602, 601, directory, "pipe:[1]", "pipe:[2]"),
        piped(603, 601, directory, "pipe:[2]"),
        process(604, parent=603, cwd=str(directory), command="pager helper"),
        piped(300, 1, directory, "pipe:[9]", "pipe:[8]"),
    ]


def test_sweep_leaves_out_the_processes_that_read_its_output(tmp_path: Path) -> None:
    world = World(lambda now: pipeline_processes(tmp_path))

    code = world.run("sweep", str(tmp_path))

    assert code == 6
    assert "1 processes left" in world.result_line()
    assert [line for line in world.lines if " pid " in line] == [
        "wait-for:   pid 300 S cpu 0.0s age 60s: sleep 100"
    ]


def test_sweep_kill_ends_no_process_that_reads_its_output(tmp_path: Path) -> None:
    alive = {300}
    world = World(lambda now: [p for p in pipeline_processes(tmp_path) if p.pid != 300 or 300 in alive])
    world.table.on_signal = lambda pid, number: alive.discard(pid)

    assert world.run("sweep", str(tmp_path), "--kill") == 0
    assert world.table.signals == [(300, signal.SIGTERM)]


def test_sweep_does_not_leave_out_what_an_ancestor_that_reads_its_output_started(tmp_path: Path) -> None:
    harness = replace(process(100, cwd="/elsewhere"), input_pipes=frozenset({"pipe:[1]"}))
    tool = replace(process(500, parent=100, cwd=str(tmp_path)), output_pipes=frozenset({"pipe:[1]"}))
    leftover = process(300, parent=100, cwd=str(tmp_path))
    world = World(lambda now: [harness, tool, leftover])

    assert world.run("sweep", str(tmp_path)) == 6


def sweep_in_a_pipeline(directory: Path, *options: str) -> subprocess.CompletedProcess[str]:
    """Run the real tool as `sweep <directory> | cat | tail -20`, every process of it inside `directory`."""
    package = Path(__file__).resolve().parents[1]
    script = f'"$0" -m waitfor sweep . {" ".join(options)} 2>&1 | cat | tail -n 20'
    return subprocess.run(
        ["sh", "-c", script, sys.executable],
        cwd=directory,
        env={**os.environ, "PYTHONPATH": str(package), "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )


def test_real_pipeline_reports_no_reader_of_its_own_output(tmp_path: Path) -> None:
    done = sweep_in_a_pipeline(tmp_path)

    assert "RESULT=done code=0" in done.stdout, done.stdout


def test_real_pipeline_still_finds_and_ends_a_leftover(tmp_path: Path) -> None:
    with subprocess.Popen(["sleep", "60"], cwd=tmp_path) as leftover:
        try:
            listed = sweep_in_a_pipeline(tmp_path)
            ended = sweep_in_a_pipeline(tmp_path, "--kill")

            assert "RESULT=leftovers code=6" in listed.stdout, listed.stdout
            assert "1 processes left" in listed.stdout and f"pid {leftover.pid} " in listed.stdout
            assert "1 processes ended (1 by TERM, 0 by KILL)" in ended.stdout, ended.stdout
            assert leftover.wait(timeout=10) == -signal.SIGTERM
        finally:
            leftover.kill()


def test_sweep_of_a_missing_directory_is_an_error(tmp_path: Path) -> None:
    world = World()

    assert world.run("sweep", str(tmp_path / "missing")) == 1


# --- command line ------------------------------------------------------------------------------------------


def test_bad_arguments_end_with_error_code_1() -> None:
    world = World()

    assert world.run("pid", "abc") == 1
    assert world.result_line().startswith("wait-for: RESULT=error code=1 wait-for: bad arguments")


def test_non_positive_pid_is_bad_arguments() -> None:
    world = World()

    assert world.run("pid", "0") == 1


def test_invalid_variable_ends_with_error() -> None:
    world = World(environment={"WAIT_POLL_S": "soon"})

    assert world.run("file", "/x") == 1
    assert "WAIT_POLL_S='soon' is not a number" in world.result_line()


def test_result_file_holds_the_result_lines(tmp_path: Path) -> None:
    world = World(lambda now: [], environment=SCALED)
    target = tmp_path / "result.txt"

    code = world.run("--result-file", str(target), "pid", "42")

    assert code == 1
    assert target.read_text(encoding="utf-8").startswith("wait-for: RESULT=error code=1")


def test_unwritable_result_file_is_an_error(tmp_path: Path) -> None:
    world = World(environment=SCALED)
    world.files.existing = lambda now: True

    assert world.run("--result-file", str(tmp_path / "no" / "file"), "file", "/x") == 1


# --- host adapters (read only; no process is started) --------------------------------------------------


def test_proc_table_sees_this_process_and_its_lineage() -> None:
    snapshot = ProcProcessTable().snapshot()

    own = snapshot.get(os.getpid())
    assert own is not None
    assert own.working_directory == Path.cwd()
    assert os.getppid() in snapshot.lineage(os.getpid()) or os.getppid() == 0


def test_subprocess_runner_reports_a_missing_program_as_127() -> None:
    result = SubprocessRunner().run(["/nonexistent/program-of-wait-for"], 5.0)

    assert result.code == 127


def test_local_files_tail_and_size(tmp_path: Path) -> None:
    log = tmp_path / "work.log"
    log.write_text("a\nb\nc\n", encoding="utf-8")
    files = LocalFiles()

    assert files.tail(log, 2) == ["b", "c"]
    assert files.size(log) == 6
    assert files.size(tmp_path / "missing") is None
    assert files.tail(tmp_path / "missing", 2) == []
