"""Watch of a GitHub Actions run through `gh api`: the run, or one attempt of it, completes."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from waitfor.answers import JsonObject
from waitfor.model import Event, Outcome, WaitError
from waitfor.ports import CommandRunner
from waitfor.processes import Signature
from waitfor.waiter import Observation

COMMAND_TIMEOUT_S = 60.0
REPOSITORY_VARIABLE = "GH_REPO"
REMOTE_ARGUMENTS = ["git", "remote", "get-url", "origin"]
REMOTE_PATTERN = re.compile(r"github\.com[:/]([\w.-]+)/([\w.-]+?)(?:\.git)?/?$")
REPOSITORY_PATTERN = re.compile(r"^[\w.-]+/[\w.-]+$")
COMPLETED = "completed"
SUCCESS = "success"
JOBS_PER_PAGE = 100
DESCRIBED_JOBS = 15


class RepositoryResolver:
    """The repository `owner/name`: GH_REPO, else the `origin` remote."""

    def __init__(self, environment: Mapping[str, str], runner: CommandRunner) -> None:
        """Read GH_REPO from `environment`, run git through `runner`."""
        self._environment = environment
        self._runner = runner

    def repository(self) -> str:
        """Return `owner/name`; raise WaitError when neither source gives one."""
        named = self._environment.get(REPOSITORY_VARIABLE, "")
        if named:
            if not REPOSITORY_PATTERN.match(named):
                raise WaitError(f"{REPOSITORY_VARIABLE}={named!r} is not owner/name")
            return named
        result = self._runner.run(REMOTE_ARGUMENTS, COMMAND_TIMEOUT_S)
        if result.code != 0:
            raise WaitError(f"no {REPOSITORY_VARIABLE} and no origin remote: {result.last_error_line()}")
        match = REMOTE_PATTERN.search(result.stdout.strip())
        if match is None:
            raise WaitError(f"the origin remote is not a GitHub repository: {result.stdout.strip()!r}")
        return f"{match.group(1)}/{match.group(2)}"


@dataclass(frozen=True)
class StepState:
    """One step of a job."""

    name: str
    status: str
    conclusion: str | None


@dataclass(frozen=True)
class JobState:
    """One job of the run with its steps."""

    name: str
    status: str
    conclusion: str | None
    steps: tuple[StepState, ...]

    def signature(self) -> Signature:
        """Return the states of the job and its steps."""
        steps = tuple((step.name, step.status, step.conclusion) for step in self.steps)
        return (self.name, self.status, self.conclusion, steps)

    def is_unsuccessful(self) -> bool:
        """Return True when the job completed with a conclusion other than success or skipped."""
        return self.status == COMPLETED and self.conclusion not in (SUCCESS, "skipped")

    def describe(self) -> str:
        """Return the job's state and its current (or last) step."""
        current = next((s for s in self.steps if s.status != COMPLETED), None)
        if current is None and self.steps:
            current = self.steps[-1]
        step = f", step {current.name!r} {current.status}" if current is not None else ""
        return f"job {self.name!r}: {self.status}/{self.conclusion or '-'}{step}"


@dataclass(frozen=True)
class RunState:
    """A run (or one attempt of it) and its jobs."""

    status: str
    conclusion: str | None
    attempt: int
    url: str
    jobs: tuple[JobState, ...]

    def signature(self) -> Signature:
        """Return the status and the states of the jobs and steps."""
        return (self.status, self.attempt, tuple(job.signature() for job in self.jobs))

    def event(self) -> Event | None:
        """Return the event once the run is completed: done for success only, failed otherwise."""
        if self.status != COMPLETED:
            return None
        detail = f"attempt {self.attempt} completed, conclusion {self.conclusion}, {self.url}"
        if self.conclusion == SUCCESS:
            return Event(Outcome.DONE, detail)
        failing = tuple(job.describe() for job in self.jobs if job.is_unsuccessful())
        return Event(Outcome.FAILED, detail, failing)

    def describe(self) -> list[str]:
        """Return the run and its jobs in words."""
        lines = [f"run attempt {self.attempt}: {self.status}/{self.conclusion or '-'} {self.url}"]
        lines.extend(job.describe() for job in self.jobs[:DESCRIBED_JOBS])
        return lines


class RunParser:
    """Turns the answers of `gh api` for a run and its jobs into a RunState."""

    def parse(self, run_text: str, jobs_text: str) -> RunState:
        """Return the state; raise WaitError on an unreadable answer or a missing field."""
        run = JsonObject.parse(run_text, "run")
        jobs = JsonObject.parse(jobs_text, "jobs").objects("jobs")
        return RunState(
            status=run.text("status"),
            conclusion=run.optional_text("conclusion"),
            attempt=run.integer("run_attempt"),
            url=run.text("html_url"),
            jobs=tuple(self._job(job) for job in jobs),
        )

    @staticmethod
    def _job(job: JsonObject) -> JobState:
        steps = tuple(
            StepState(step.text("name"), step.text("status"), step.optional_text("conclusion"))
            for step in job.objects("steps")
        )
        return JobState(job.text("name"), job.text("status"), job.optional_text("conclusion"), steps)


class RunReader:
    """Reads a run (or one attempt) and its jobs with `gh api`."""

    def __init__(self, runner: CommandRunner, repository: str, run_id: int, attempt: int | None) -> None:
        """Read run `run_id` (its attempt `attempt` when given) of `repository`."""
        base = f"repos/{repository}/actions/runs/{run_id}"
        self._run_path = base if attempt is None else f"{base}/attempts/{attempt}"
        self._runner = runner
        self._parser = RunParser()

    def read(self) -> RunState:
        """Return the state of the run; raise WaitError when gh fails (also: the run does not exist)."""
        run_text = self._get(self._run_path)
        jobs_text = self._get(f"{self._run_path}/jobs?per_page={JOBS_PER_PAGE}")
        return self._parser.parse(run_text, jobs_text)

    def _get(self, path: str) -> str:
        result = self._runner.run(["gh", "api", path], COMMAND_TIMEOUT_S)
        if result.code != 0:
            raise WaitError(f"gh api {path} exited with {result.code}: {result.last_error_line()}")
        return result.stdout


class CiRunWatch:
    """A CI run (or one attempt) completes; progress is its status and the states of its jobs and steps."""

    def __init__(self, run_id: int, attempt: int | None, reader: RunReader) -> None:
        """Wait for run `run_id` read by `reader`."""
        self._run_id = run_id
        self._attempt = attempt
        self._reader = reader
        self._state: RunState | None = None

    def subject(self) -> str:
        """Return what is waited for."""
        attempt = "" if self._attempt is None else f" attempt {self._attempt}"
        return f"ci-run {self._run_id}{attempt}"

    def observe(self) -> Observation:
        """Read the run once."""
        self._state = self._reader.read()
        return Observation(self._state.signature(), self._state.event())

    def diagnosis(self) -> list[str]:
        """Return the run and its jobs as the last look found them."""
        return self._state.describe() if self._state is not None else []
