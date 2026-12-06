"""The steps of a CI run (GitHub Actions) in the CSV form of the journal."""

from __future__ import annotations

import csv
import io
import json
import subprocess
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

from run_times.journal import EVENT_BEGIN, EVENT_END, JOURNAL_HEADER

CI_SET = "ci"
UNACCOUNTED = "unaccounted"
RESULT_SKIPPED = "skipped"
RESULTS = {
    "success": "ok",
    "failure": "failed",
    "skipped": RESULT_SKIPPED,
    "cancelled": "cancelled",
    "timed_out": "failed",
}
TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
JOBS_PATH = "repos/{{owner}}/{{repo}}/actions/runs/{run_id}/jobs?filter=latest&per_page=100"
RUN_PATH = "repos/{{owner}}/{{repo}}/actions/runs/{run_id}"


class CiDataError(Exception):
    """The run data of GitHub cannot be read or is not complete."""


class GitHubApi(Protocol):
    """Port: a read-only query of the GitHub REST API; returns the JSON text."""

    def get(self, path: str) -> str:
        """Return the answer for `path`."""
        ...


class GhCliApi:
    """The port through the `gh` command (read-only `gh api`)."""

    def get(self, path: str) -> str:
        """Run `gh api <path>` once; no retry."""
        try:
            done = subprocess.run(["gh", "api", path], capture_output=True, text=True, check=False)
        except OSError as error:
            raise CiDataError(f"cannot run gh: {error}") from error
        if done.returncode != 0:
            raise CiDataError(f"gh api {path} failed ({done.returncode}): {done.stderr.strip()}")
        return done.stdout


def parse_time(text: str) -> datetime:
    """Parse a GitHub timestamp (UTC, `Z` suffix)."""
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


@dataclass(frozen=True)
class CiStep:
    """One step of a job; `begin` and `end` are None for a step that did not run."""

    name: str
    begin: datetime | None
    end: datetime | None
    result: str


@dataclass(frozen=True)
class CiJob:
    """One job with its steps in order."""

    name: str
    begin: datetime
    end: datetime
    steps: list[CiStep]


class CiRunData:
    """The jobs and the attempt of one run, read from JSON of `gh api` or from a recorded file."""

    def __init__(self, run_id: str, attempt: int, jobs: list[CiJob]) -> None:
        """Hold the parsed run."""
        self._run_id = run_id
        self._attempt = attempt
        self._jobs = jobs

    @classmethod
    def from_file(cls, run_id: str, path: Path) -> CiRunData:
        """Read a file `{"run": {...}, "jobs": [...]}` (the recorded form of the two answers)."""
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise CiDataError(f"cannot read {path}: {error}") from error
        return cls.from_parts(run_id, data.get("run", {}), data.get("jobs", []))

    @classmethod
    def from_api(cls, run_id: str, api: GitHubApi) -> CiRunData:
        """Query the run and its jobs (latest attempt) through the port."""
        try:
            run = json.loads(api.get(RUN_PATH.format(run_id=run_id)))
            jobs = json.loads(api.get(JOBS_PATH.format(run_id=run_id))).get("jobs", [])
        except ValueError as error:
            raise CiDataError(f"unreadable answer of GitHub: {error}") from error
        return cls.from_parts(run_id, run, jobs)

    @classmethod
    def from_parts(cls, run_id: str, run: dict[str, Any], jobs: list[dict[str, Any]]) -> CiRunData:
        """Build from the parsed run object and job list."""
        if "run_attempt" not in run:
            raise CiDataError("the run has no run_attempt")
        if not jobs:
            raise CiDataError("the run has no jobs")
        return cls(run_id, int(run["run_attempt"]), [cls._job(job) for job in jobs])

    @classmethod
    def _job(cls, job: dict[str, Any]) -> CiJob:
        if not job.get("started_at") or not job.get("completed_at"):
            raise CiDataError(f"job {job.get('name')!r} is not complete")
        steps = [cls._step(job["name"], step) for step in sorted(job["steps"], key=lambda s: s["number"])]
        return CiJob(job["name"], parse_time(job["started_at"]), parse_time(job["completed_at"]), steps)

    @staticmethod
    def _step(job_name: str, step: dict[str, Any]) -> CiStep:
        conclusion = step.get("conclusion")
        if conclusion not in RESULTS:
            raise CiDataError(f"step {job_name}/{step['name']} has the conclusion {conclusion!r}")
        started, completed = step.get("started_at"), step.get("completed_at")
        if conclusion == "skipped" or not started or not completed:
            return CiStep(step["name"], None, None, RESULTS[conclusion])
        return CiStep(step["name"], parse_time(started), parse_time(completed), RESULTS[conclusion])

    @property
    def journal_run(self) -> str:
        """The run id written in the rows: `ci-<run id>-<attempt>`."""
        return f"ci-{self._run_id}-{self._attempt}"

    @property
    def jobs(self) -> list[CiJob]:
        """The jobs of the attempt."""
        return list(self._jobs)


class CiJobRemainder:
    """The time of a job that none of its steps covers."""

    def __init__(self, job: CiJob) -> None:
        """Hold the job."""
        self._job = job

    @property
    def block(self) -> str:
        """Name of the block: `<job>/unaccounted`."""
        return f"{self._job.name}/{UNACCOUNTED}"

    @property
    def seconds(self) -> timedelta:
        """The job time minus the sum of its steps (never negative)."""
        covered = sum(((s.end - s.begin) for s in self._job.steps if s.begin and s.end), timedelta())
        return max(self._job.end - self._job.begin - covered, timedelta())


class CiStepRows:
    """The rows of the journal for the steps of a run."""

    def __init__(self, data: CiRunData) -> None:
        """Hold the run data."""
        self._data = data

    def rows(self) -> list[list[str]]:
        """Rows `[time, run, set, block, event, result]` ordered by time (stable)."""
        rows: list[tuple[datetime, list[str]]] = []
        for job in self._data.jobs:
            rows.extend(self._job_rows(job))
        rows.sort(key=lambda item: item[0])
        return [fields for _, fields in rows]

    def _job_rows(self, job: CiJob) -> list[tuple[datetime, list[str]]]:
        rows: list[tuple[datetime, list[str]]] = []
        previous_end = job.begin
        for step in job.steps:
            begin, end = step.begin or previous_end, step.end or previous_end
            block = f"{job.name}/{step.name}"
            rows.append((begin, self._row(begin, block, EVENT_BEGIN, "")))
            rows.append((end, self._row(end, block, EVENT_END, step.result)))
            previous_end = end
        remainder = CiJobRemainder(job)
        start = previous_end  # written after the last step, as one block
        finish = start + remainder.seconds
        rows.append((start, self._row(start, remainder.block, EVENT_BEGIN, "")))
        rows.append((finish, self._row(finish, remainder.block, EVENT_END, "ok")))
        return rows

    def _row(self, moment: datetime, block: str, event: str, result: str) -> list[str]:
        return [moment.strftime(TIME_FORMAT), self._data.journal_run, CI_SET, block, event, result]

    def csv(self) -> str:
        """Return the journal text with its header."""
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(JOURNAL_HEADER)
        writer.writerows(self.rows())
        return buffer.getvalue()
