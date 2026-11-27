from datetime import UTC, datetime
from pathlib import Path

import pytest

from ci_cache.answers import RecordedAnswers
from ci_cache.model import CacheEntry, CacheInventory, CiCacheError, CleanupPolicy

ANSWERS = Path(__file__).parent / "answers"
NOW = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)


def selected(policy: CleanupPolicy) -> dict[int, str]:
    inventory = RecordedAnswers(ANSWERS).inventory()
    return {candidate.entry.entry_id: candidate.reason for candidate in policy.select(inventory, NOW)}


def default_policy(max_age_days: int = 3) -> CleanupPolicy:
    return CleanupPolicy(max_age_days, RecordedAnswers(ANSWERS).closed_pull_requests(), scope=None)


def test_selects_entries_of_closed_pull_requests_and_entries_unused_for_the_maximum_age() -> None:
    result = selected(default_policy())

    assert result == {
        103: "pull request #43 closed",
        102: "pull request #43 closed",
        108: "not used for 3 days",
        104: "not used for 3 days",
    }


def test_keeps_recent_entries_of_open_pull_requests_and_branches() -> None:
    result = selected(default_policy())

    assert {101, 105, 106, 107, 109, 110, 111, 112}.isdisjoint(result)


def test_lists_an_entry_once_with_the_closed_pull_request_as_reason_when_it_is_also_old() -> None:
    result = selected(default_policy(max_age_days=0))

    assert result[103] == "pull request #43 closed"
    assert len(result) == 12


def test_a_longer_maximum_age_keeps_entries_used_within_it() -> None:
    result = selected(default_policy(max_age_days=8))

    assert set(result) == {102, 103}


def test_scope_selects_every_index_entry_of_the_scope_and_nothing_else() -> None:
    result = selected(CleanupPolicy(3, frozenset({43}), scope="dev-web"))

    assert result == {102: "scope dev-web", 106: "scope dev-web", 107: "scope dev-web"}


def test_scope_does_not_match_a_scope_that_only_shares_its_prefix() -> None:
    result = selected(CleanupPolicy(3, frozenset(), scope="dev-strategy"))

    assert result == {}


def test_candidates_come_largest_first() -> None:
    inventory = RecordedAnswers(ANSWERS).inventory()

    sizes = [candidate.entry.size_bytes for candidate in default_policy().select(inventory, NOW)]

    assert sizes == sorted(sizes, reverse=True)


def test_an_entry_exactly_at_the_maximum_age_is_kept() -> None:
    entry = CacheEntry(
        1, "index-dev-web-1-3f2a9c1d", "refs/heads/main", 10, datetime(2026, 11, 24, 12, 0, tzinfo=UTC)
    )

    result = CleanupPolicy(3, frozenset(), None).select(CacheInventory([entry]), NOW)

    assert result == []


def test_rejects_a_negative_maximum_age() -> None:
    with pytest.raises(CiCacheError):
        CleanupPolicy(-1, frozenset(), None)


def test_rejects_an_empty_scope() -> None:
    with pytest.raises(CiCacheError):
        CleanupPolicy(3, frozenset(), "")
