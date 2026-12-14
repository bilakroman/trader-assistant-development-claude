"""Watch of a GitHub Actions run through `gh api`: the run, or one attempt of it, completes.

The run is named by its id, or found by the commit it checks; a run that does not exist yet is waited for.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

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
SKIPPED = "skipped"
CI_WORKFLOW = "ci.yaml"
PULL_REQUEST_EVENT = "pull_request"
SHORT_SHA = 7
NO_RUN_SIGNATURE = ("no run",)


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


class GitHubApi:
    """Reads of the repository through `gh api`."""

    def __init__(self, runner: CommandRunner, repository: str) -> None:
        """Read `repository` (owner/name) through `runner`."""
        self._runner = runner
        self._base = f"repos/{repository}"

    def get(self, path: str) -> str:
        """Return the answer of `repos/<repository>/<path>`; raise WaitError when gh fails."""
        full = f"{self._base}/{path}"
        result = self._runner.run(["gh", "api", full], COMMAND_TIMEOUT_S)
        if result.code != 0:
            raise WaitError(f"gh api {full} exited with {result.code}: {result.last_error_line()}")
        return result.stdout


class CommitResolver:
    """The full SHA of a commit or of the head of a pull request, as GitHub knows it."""

    def __init__(self, api: GitHubApi) -> None:
        """Ask `api`."""
        self._api = api

    def of_commit(self, sha: str) -> str:
        """Return the full SHA of `sha`; raise WaitError when GitHub has no such commit."""
        return JsonObject.parse(self._api.get(f"commits/{sha}"), "commit").text("sha")

    def of_pull_request(self, number: int) -> str:
        """Return the SHA of the head commit of pull request `number`."""
        answer = JsonObject.parse(self._api.get(f"pulls/{number}"), "pull request")
        return answer.child("head").text("sha")


class RunSource(Protocol):
    """Where the run to wait for comes from."""

    def name(self) -> str:
        """Return how the caller named the run."""
        ...

    def find(self) -> int | None:
        """Return the id of the run, None while it does not exist."""
        ...

    def found(self, run_id: int) -> str:
        """Return the name once the run is known."""
        ...

    def missing(self) -> str:
        """Return in words that there is no run yet."""
        ...


class GivenRun:
    """A run named by its id."""

    def __init__(self, run_id: int, attempt: int | None) -> None:
        """Name run `run_id`, its attempt `attempt` when given."""
        self._run_id = run_id
        self._attempt = attempt

    def name(self) -> str:
        """Return the id and the attempt."""
        attempt = "" if self._attempt is None else f" attempt {self._attempt}"
        return f"{self._run_id}{attempt}"

    def find(self) -> int | None:
        """Return the id."""
        return self._run_id

    def found(self, run_id: int) -> str:
        """Return the same name."""
        return self.name()

    def missing(self) -> str:
        """Return in words that there is no run (the id is always known)."""
        return f"no run {self._run_id}"


class CommitRun:
    """The newest run of the CI workflow for a commit, of one event when given."""

    def __init__(self, api: GitHubApi, sha: str, label: str, event: str | None) -> None:
        """Search the runs of commit `sha` (full SHA), named `label`, of `event` when given."""
        self._api = api
        self._sha = sha
        self._label = label
        self._event = event

    def name(self) -> str:
        """Return the label."""
        return self._label

    def find(self) -> int | None:
        """Return the id of the newest run, None while GitHub lists none."""
        event = "" if self._event is None else f"&event={self._event}"
        path = f"actions/workflows/{CI_WORKFLOW}/runs?head_sha={self._sha}{event}"
        runs = JsonObject.parse(self._api.get(path), "runs").objects("workflow_runs")
        return max((run.integer("id") for run in runs), default=None)

    def found(self, run_id: int) -> str:
        """Return the label and the id of the run."""
        return f"{self._label} run {run_id}"

    def missing(self) -> str:
        """Return in words that there is no run yet."""
        event = "" if self._event is None else f" for the event {self._event}"
        return f"GitHub lists no run of {CI_WORKFLOW}{event} for commit {self._sha}"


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
        return self.status == COMPLETED and self.conclusion not in (SUCCESS, SKIPPED)

    def describe_failure(self) -> str:
        """Return the job's conclusion and the names of its unsuccessful steps."""
        failed = [
            repr(step.name)
            for step in self.steps
            if step.status == COMPLETED and step.conclusion not in (SUCCESS, SKIPPED)
        ]
        steps = f"failed steps: {', '.join(failed)}" if failed else "no failed step"
        return f"job {self.name!r}: {self.status}/{self.conclusion or '-'}, {steps}"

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
        failing = tuple(job.describe_failure() for job in self.jobs if job.is_unsuccessful())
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
    """Reads a run (or one attempt) and its jobs."""

    def __init__(self, api: GitHubApi, run_id: int, attempt: int | None) -> None:
        """Read run `run_id` (its attempt `attempt` when given)."""
        base = f"actions/runs/{run_id}"
        self._run_path = base if attempt is None else f"{base}/attempts/{attempt}"
        self._api = api
        self._parser = RunParser()

    def read(self) -> RunState:
        """Return the state of the run; raise WaitError when gh fails (also: the run does not exist)."""
        run_text = self._api.get(self._run_path)
        jobs_text = self._api.get(f"{self._run_path}/jobs?per_page={JOBS_PER_PAGE}")
        return self._parser.parse(run_text, jobs_text)


class CiRunWatch:
    """A CI run (or one attempt) appears and completes.

    Progress is its status and the states of its jobs and steps; while there is no run, there is none.
    """

    def __init__(self, source: RunSource, api: GitHubApi, attempt: int | None) -> None:
        """Wait for the run of `source`, read through `api`."""
        self._source = source
        self._api = api
        self._attempt = attempt
        self._run_id: int | None = None
        self._reader: RunReader | None = None
        self._state: RunState | None = None

    def subject(self) -> str:
        """Return what is waited for, with the run id once it is known."""
        name = self._source.name() if self._run_id is None else self._source.found(self._run_id)
        return f"ci-run {name}"

    def observe(self) -> Observation:
        """Find the run if it is not known yet, then read it once."""
        if self._reader is None:
            self._run_id = self._source.find()
            if self._run_id is None:
                return Observation(NO_RUN_SIGNATURE)
            self._reader = RunReader(self._api, self._run_id, self._attempt)
        self._state = self._reader.read()
        return Observation(self._state.signature(), self._state.event())

    def diagnosis(self) -> list[str]:
        """Return the run and its jobs as the last look found them."""
        return self._state.describe() if self._state is not None else [self._source.missing()]
