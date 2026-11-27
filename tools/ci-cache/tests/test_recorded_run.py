"""The answers recorded after the cold CI run 46011540582 of pull request #42 (T-I4-01)."""

from datetime import UTC, datetime
from pathlib import Path

from ci_cache.answers import RecordedAnswers
from ci_cache.model import BLOB_SCOPE, CleanupPolicy

ANSWERS = Path(__file__).parent / "answers-run-46011540582"
SCOPES = {
    "dev-market-data",
    "dev-strategy-execution",
    "dev-gateway",
    "dev-web",
    "dev-strategy-outcomes",
    "dev-strategy-management",
    "dev-tools",
    "secrets",
    "govulncheck",
    "contracts",
    "pip-audit",
}
DAY_AFTER = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)


def test_every_index_entry_of_the_run_belongs_to_a_toolchain_scope() -> None:
    groups = {group.name: group.count for group in RecordedAnswers(ANSWERS).inventory().by_scope()}

    assert groups == {BLOB_SCOPE: 74} | dict.fromkeys(SCOPES, 1)


def test_entries_of_an_open_pull_request_used_a_day_ago_are_kept() -> None:
    answers = RecordedAnswers(ANSWERS)

    result = CleanupPolicy(3, answers.closed_pull_requests(), None).select(answers.inventory(), DAY_AFTER)

    assert result == []


def test_every_entry_of_the_pull_request_is_listed_once_it_is_closed() -> None:
    inventory = RecordedAnswers(ANSWERS).inventory()

    result = CleanupPolicy(3, frozenset({42}), None).select(inventory, DAY_AFTER)

    assert len(result) == 85
    assert {candidate.reason for candidate in result} == {"pull request #42 closed"}


def test_scope_lists_only_the_index_of_that_scope() -> None:
    inventory = RecordedAnswers(ANSWERS).inventory()

    result = CleanupPolicy(3, frozenset(), "dev-web").select(inventory, DAY_AFTER)

    assert [candidate.entry.key for candidate in result] == ["index-dev-web-1-e8fd0ad9#1"]
