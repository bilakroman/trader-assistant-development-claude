import copy
import io
import json
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from run_times.ci import CiDataError, CiJobRemainder, CiRunData, CiStepRows
from run_times.cli import Application
from run_times.history import RunHistory
from run_times.journal import Journal
from run_times.load import CollectorCsv
from run_times.report import DurationsFile, RunReport

SAMPLE = Path(__file__).parent / "samples" / "ci-run-47538260714.json"
RUN_ID = "47538260714"


def sample() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(SAMPLE.read_text(encoding="utf-8"))
    return data


def data_of(document: dict[str, Any]) -> CiRunData:
    return CiRunData.from_parts(RUN_ID, document["run"], document["jobs"])


class FakeGitHub:
    def __init__(self, document: dict[str, Any]) -> None:
        self.paths: list[str] = []
        self._document = document

    def get(self, path: str) -> str:
        self.paths.append(path)
        if path.endswith("/jobs?filter=latest&per_page=100"):
            return json.dumps({"total_count": 1, "jobs": self._document["jobs"]})
        return json.dumps(self._document["run"])


def test_every_step_has_begin_end_and_result() -> None:
    data = CiRunData.from_file(RUN_ID, SAMPLE)

    journal = Journal.from_text(CiStepRows(data).csv())

    names = {f"{job.name}/{step.name}" for job in data.jobs for step in job.steps}
    spans = {span.name: span for span in journal.spans}
    assert names <= set(spans)
    assert all(spans[name].result == "ok" for name in names)
    assert journal.problems == []
    assert journal.run_id == "ci-47538260714-2"


def test_steps_and_remainder_equal_the_job_time() -> None:
    data = CiRunData.from_file(RUN_ID, SAMPLE)
    job = data.jobs[0]

    journal = Journal.from_text(CiStepRows(data).csv())

    total = sum(span.seconds for span in journal.spans)
    assert total == (job.end - job.begin).total_seconds()
    remainder = next(s for s in journal.spans if s.name == "checks/unaccounted")
    assert remainder.seconds == CiJobRemainder(job).seconds.total_seconds() == 2.0


def test_step_cancelled_by_a_failure() -> None:
    document = copy.deepcopy(sample())
    steps = document["jobs"][0]["steps"]
    steps[7]["conclusion"] = "failure"
    for step in steps[8:11]:
        step["conclusion"] = "cancelled"
    steps[11]["conclusion"] = "skipped"
    steps[11]["started_at"] = None
    steps[11]["completed_at"] = None

    journal = Journal.from_text(CiStepRows(data_of(document)).csv())

    results = {span.name: span.result for span in journal.spans}
    assert results["checks/Lint"] == "failed"
    assert results["checks/Unit tests"] == "cancelled"
    assert results["checks/Cache report"] == "skipped"
    assert journal.problems == []


def test_skipped_step_is_zero_length_at_the_end_of_the_previous_step() -> None:
    document = copy.deepcopy(sample())
    steps = document["jobs"][0]["steps"]
    steps[4]["conclusion"] = "skipped"
    steps[4]["started_at"] = None
    steps[4]["completed_at"] = None

    journal = Journal.from_text(CiStepRows(data_of(document)).csv())

    span = next(s for s in journal.spans if s.name == "checks/Expose the Actions cache service")
    assert span.result == "skipped" and span.seconds == 0
    assert span.begin.isoformat() == "2026-12-05T15:54:54+00:00"


def test_rerun_attempt_is_in_the_run_id() -> None:
    document = copy.deepcopy(sample())
    document["run"]["run_attempt"] = 3

    assert data_of(document).journal_run == "ci-47538260714-3"


def test_step_without_a_conclusion_is_an_error() -> None:
    document = copy.deepcopy(sample())
    document["jobs"][0]["steps"][0]["conclusion"] = None

    with pytest.raises(CiDataError):
        data_of(document)


def test_job_that_is_not_complete_is_an_error() -> None:
    document = copy.deepcopy(sample())
    document["jobs"][0]["completed_at"] = None

    with pytest.raises(CiDataError):
        data_of(document)


def test_remainder_is_never_negative() -> None:
    document = copy.deepcopy(sample())
    document["jobs"][0]["completed_at"] = document["jobs"][0]["started_at"]

    assert CiJobRemainder(data_of(document).jobs[0]).seconds == timedelta()


def test_data_from_the_api_port() -> None:
    api = FakeGitHub(sample())

    data = CiRunData.from_api(RUN_ID, api)

    assert data.journal_run == "ci-47538260714-2"
    assert api.paths == [
        "repos/{owner}/{repo}/actions/runs/47538260714",
        "repos/{owner}/{repo}/actions/runs/47538260714/jobs?filter=latest&per_page=100",
    ]


def run_ci(tmp_path: Path, argv: list[str], api: FakeGitHub | None = None) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    github = api or FakeGitHub(sample())
    code = Application(RunHistory(tmp_path), CollectorCsv(tmp_path / "c"), out, err, github).run(argv)
    return code, out.getvalue(), err.getvalue()


def test_cli_prints_csv_from_file_and_from_the_api(tmp_path: Path) -> None:
    code, from_file, _ = run_ci(tmp_path, ["ci", RUN_ID, "--from-file", str(SAMPLE)])
    code_api, from_api, _ = run_ci(tmp_path, ["ci", RUN_ID])

    assert code == code_api == 0
    assert from_file == from_api
    assert from_file.startswith("time,run,set,block,event,result\n")


def test_cli_out_writes_once_and_never_overwrites(tmp_path: Path) -> None:
    target = tmp_path / "hist" / "ci"

    code, printed, _ = run_ci(tmp_path, ["ci", RUN_ID, "--out", str(target)])
    again, _, error = run_ci(tmp_path, ["ci", RUN_ID, "--out", str(target)])

    assert code == 0
    assert (target / f"ci-{RUN_ID}.csv").read_text(encoding="utf-8") == printed
    assert again == 1 and "exists" in error


def test_cli_reports_a_missing_file(tmp_path: Path) -> None:
    code, _, error = run_ci(tmp_path, ["ci", RUN_ID, "--from-file", str(tmp_path / "none.json")])

    assert code == 1 and "cannot read" in error


def test_report_accepts_the_ci_csv_unchanged(tmp_path: Path) -> None:
    _, text, _ = run_ci(tmp_path, ["ci", RUN_ID, "--from-file", str(SAMPLE)])
    path = tmp_path / "ci.csv"
    path.write_text(text, encoding="utf-8")

    code, report, _ = run_ci(tmp_path, [str(path)])

    assert code == 0
    assert "checks/Build toolchain images" in report and "checks/unaccounted" in report
    journal = Journal.from_path(path)
    assert RunReport("ci", journal, DurationsFile.from_path(tmp_path / "none")).render(None)
