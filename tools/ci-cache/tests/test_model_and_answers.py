from datetime import UTC, datetime
from pathlib import Path

import pytest

from ci_cache.answers import RecordedAnswers
from ci_cache.model import BLOB_SCOPE, OTHER_SCOPE, CacheEntry, CacheUsage, CiCacheError

ANSWERS = Path(__file__).parent / "answers"
USED = datetime(2026, 11, 27, 9, 0, tzinfo=UTC)


def entry(key: str = "index-dev-web-1-3f2a9c1d", ref: str = "refs/heads/main") -> CacheEntry:
    return CacheEntry(7, key, ref, 100, USED)


@pytest.mark.parametrize(
    ("key", "scope"),
    [
        ("index-dev-strategy-outcomes-1-0a1b2c3d", "dev-strategy-outcomes"),
        ("index-pip-audit-1-0a1b2c3d-sig", "pip-audit"),
        ("index-dev-strategy-management-1-e8fd0ad9#1", "dev-strategy-management"),
        ("buildkit-blob-1-sha256:5d41402abc4b2a76", BLOB_SCOPE),
        ("setup-python-Linux-x64", OTHER_SCOPE),
    ],
)
def test_scope_comes_from_the_buildkit_index_key(key: str, scope: str) -> None:
    assert entry(key=key).scope() == scope


@pytest.mark.parametrize(
    ("ref", "number"),
    [
        ("refs/pull/43/merge", 43),
        ("refs/pull/7/head", 7),
        ("refs/heads/main", None),
        ("refs/heads/pull/4", None),
    ],
)
def test_pull_request_number_comes_from_the_ref(ref: str, number: int | None) -> None:
    assert entry(ref=ref).pull_request_number() == number


def test_entry_rejects_a_time_without_time_zone() -> None:
    with pytest.raises(CiCacheError):
        CacheEntry(7, "k", "refs/heads/main", 1, datetime(2026, 11, 27, 9, 0))


def test_entry_rejects_a_negative_size() -> None:
    with pytest.raises(CiCacheError):
        CacheEntry(7, "k", "refs/heads/main", -1, USED)


def test_usage_reaches_a_threshold_at_equal_size() -> None:
    assert CacheUsage(8_000_000_000, 3).reaches(8_000_000_000)
    assert not CacheUsage(7_999_999_999, 3).reaches(8_000_000_000)


def test_reads_the_recorded_usage() -> None:
    assert RecordedAnswers(ANSWERS).usage() == CacheUsage(3_460_011_000, 12)


def test_reads_every_recorded_entry_largest_first() -> None:
    entries = RecordedAnswers(ANSWERS).inventory().entries()

    assert [e.entry_id for e in entries[:3]] == [103, 101, 105]
    assert len(entries) == 12
    assert entries[0].last_accessed_at == datetime(2026, 11, 27, 9, 9, tzinfo=UTC)


def test_reads_the_closed_pull_requests() -> None:
    assert RecordedAnswers(ANSWERS).closed_pull_requests() == frozenset({41, 43})


def test_groups_by_scope_sum_the_entries() -> None:
    groups = {group.name: group for group in RecordedAnswers(ANSWERS).inventory().by_scope()}

    assert groups[BLOB_SCOPE].count == 7
    assert groups[BLOB_SCOPE].size_bytes == 3_400_000_000
    assert groups["dev-web"].count == 3


def test_groups_by_ref_come_largest_first() -> None:
    groups = RecordedAnswers(ANSWERS).inventory().by_ref()

    assert [group.name for group in groups][:3] == [
        "refs/pull/43/merge",
        "refs/heads/main",
        "refs/heads/integration/i4",
    ]


def test_a_missing_answer_file_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(CiCacheError, match="cannot read"):
        RecordedAnswers(tmp_path).usage()


def test_an_entry_without_size_is_an_error(tmp_path: Path) -> None:
    (tmp_path / "caches.jsonl").write_text(
        '{"id": 1, "key": "k", "ref": "r", "last_accessed_at": "2026-11-27T09:00:00Z"}\n'
    )

    with pytest.raises(CiCacheError, match="size_in_bytes"):
        RecordedAnswers(tmp_path).inventory()


def test_an_answer_that_is_not_json_is_an_error(tmp_path: Path) -> None:
    (tmp_path / "usage.json").write_text("<html>rate limited</html>")

    with pytest.raises(CiCacheError, match="not JSON"):
        RecordedAnswers(tmp_path).usage()
