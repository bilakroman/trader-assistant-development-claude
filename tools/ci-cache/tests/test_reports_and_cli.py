import io
import shutil
from datetime import UTC, datetime
from pathlib import Path

from ci_cache.answers import RecordedAnswers
from ci_cache.cli import EXIT_FAILURE, EXIT_OK, Application
from ci_cache.model import CacheUsage
from ci_cache.reports import GithubReport, SizeFormat, TextReport

ANSWERS = Path(__file__).parent / "answers"
NOW = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)


class FixedClock:
    def now(self) -> datetime:
        return NOW


def run(argv: list[str]) -> tuple[int, str, str]:
    stdout, stderr = io.StringIO(), io.StringIO()
    code = Application(stdout, stderr, FixedClock()).run(argv)
    return code, stdout.getvalue(), stderr.getvalue()


def test_github_report_lists_usage_and_the_ten_largest_entries() -> None:
    answers = RecordedAnswers(ANSWERS)

    report = GithubReport(SizeFormat()).render(answers.usage(), answers.inventory())

    assert "Usage: 3.46 GB of 10.00 GB in 12 entries" in report
    assert report.count("| `refs/") == 10
    assert "`index-dev-web-1-3f2a9c1d-sig`" not in report
    assert "::warning" not in report


def test_github_report_starts_with_a_warning_command_at_eight_gigabytes() -> None:
    inventory = RecordedAnswers(ANSWERS).inventory()

    report = GithubReport(SizeFormat()).render(CacheUsage(8_000_000_000, 12), inventory)

    assert report.startswith("::warning title=CI cache::")


def test_text_report_groups_by_ref_and_by_scope() -> None:
    answers = RecordedAnswers(ANSWERS)

    report = TextReport(SizeFormat()).render(answers.usage(), answers.inventory())

    assert "By ref:" in report
    assert "By scope:" in report
    assert "dev-strategy-outcomes" in report
    assert "WARNING" not in report


def test_text_report_warns_at_eight_gigabytes() -> None:
    report = TextReport(SizeFormat()).render(
        CacheUsage(9_000_000_000, 1), RecordedAnswers(ANSWERS).inventory()
    )

    assert "WARNING" in report


def test_clean_lists_the_candidates_and_writes_exactly_them_to_the_selection_file(tmp_path: Path) -> None:
    answers = tmp_path / "answers"
    shutil.copytree(ANSWERS, answers)
    selection = tmp_path / "selected.tsv"

    code, stdout, _ = run(
        ["clean", "--answers", str(answers), "--max-age-days", "3", "--selected-file", str(selection)]
    )

    assert code == EXIT_OK
    assert "Cache entries to delete: 4" in stdout
    assert [line.split("\t")[0] for line in selection.read_text().splitlines()] == [
        "103",
        "108",
        "102",
        "104",
    ]


def test_clean_with_nothing_to_delete_writes_an_empty_selection(tmp_path: Path) -> None:
    selection = tmp_path / "selected.tsv"

    code, stdout, _ = run(
        [
            "clean",
            "--answers",
            str(ANSWERS),
            "--max-age-days",
            "3",
            "--scope",
            "none",
            "--selected-file",
            str(selection),
        ]
    )

    assert code == EXIT_OK
    assert "No cache entries to delete." in stdout
    assert selection.read_text() == ""


def test_report_fails_with_a_message_on_unreadable_answers(tmp_path: Path) -> None:
    code, _, stderr = run(["report", "--answers", str(tmp_path)])

    assert code == EXIT_FAILURE
    assert stderr.startswith("ci-cache: cannot read")
