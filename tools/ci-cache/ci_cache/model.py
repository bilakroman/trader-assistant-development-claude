"""Value objects of the GitHub Actions cache: entries, usage, inventory and the cleanup policy."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

# buildkit's gha cache (moby/buildkit cache/remotecache/gha): layer blobs are content-addressed and shared
# by every scope; the index of a scope is `index-<scope>-<version>-<8 hex>`, `-sig` for
# signed caches, `#<n>` appended by the cache service v2.
BLOB_KEY_PREFIX = "buildkit-blob-"
BLOB_SCOPE = "(layer blobs)"
OTHER_SCOPE = "(other)"
_INDEX_KEY = re.compile(r"^index-(?P<scope>.+)-[0-9]+-[0-9a-f]{8}(-sig)?(#[0-9]+)?$")
_PULL_REQUEST_REF = re.compile(r"^refs/pull/(?P<number>[0-9]+)/(merge|head)$")


class CiCacheError(ValueError):
    """Input that the cache tool cannot interpret."""


@dataclass(frozen=True)
class CacheEntry:
    """One entry of the repository's Actions cache."""

    entry_id: int
    key: str
    ref: str
    size_bytes: int
    last_accessed_at: datetime

    def __post_init__(self) -> None:
        """Reject entries that cannot come from the API."""
        if self.entry_id <= 0:
            raise CiCacheError(f"cache entry id must be positive, got {self.entry_id}")
        if self.size_bytes < 0:
            raise CiCacheError(f"cache entry {self.entry_id} has a negative size")
        if self.last_accessed_at.tzinfo is None:
            raise CiCacheError(f"cache entry {self.entry_id} has a time without time zone")

    def scope(self) -> str:
        """Return the build cache scope of an index entry, or the group of a blob or foreign entry."""
        if self.key.startswith(BLOB_KEY_PREFIX):
            return BLOB_SCOPE
        match = _INDEX_KEY.match(self.key)
        return match.group("scope") if match else OTHER_SCOPE

    def pull_request_number(self) -> int | None:
        """Return the pull request whose ref wrote the entry, if any."""
        match = _PULL_REQUEST_REF.match(self.ref)
        return int(match.group("number")) if match else None

    def unused_since(self, cutoff: datetime) -> bool:
        """Tell whether the entry was last used before the cutoff."""
        return self.last_accessed_at < cutoff


@dataclass(frozen=True)
class CacheUsage:
    """The repository's cache usage as GitHub reports it."""

    size_bytes: int
    count: int

    def reaches(self, threshold_bytes: int) -> bool:
        """Tell whether the usage has reached the threshold."""
        return self.size_bytes >= threshold_bytes


@dataclass(frozen=True)
class CacheGroup:
    """Entries summed by ref or by scope."""

    name: str
    count: int
    size_bytes: int
    last_accessed_at: datetime


class CacheInventory:
    """All entries of the repository's cache."""

    def __init__(self, entries: list[CacheEntry]) -> None:
        """Keep the entries, largest first."""
        self._entries = tuple(sorted(entries, key=lambda entry: (-entry.size_bytes, entry.entry_id)))

    def entries(self) -> tuple[CacheEntry, ...]:
        """Return every entry, largest first."""
        return self._entries

    def largest(self, limit: int) -> tuple[CacheEntry, ...]:
        """Return the `limit` largest entries."""
        return self._entries[:limit]

    def by_ref(self) -> list[CacheGroup]:
        """Sum the entries per ref, largest group first."""
        return self._grouped({entry.entry_id: entry.ref for entry in self._entries})

    def by_scope(self) -> list[CacheGroup]:
        """Sum the entries per scope, largest group first."""
        return self._grouped({entry.entry_id: entry.scope() for entry in self._entries})

    def _grouped(self, name_of: dict[int, str]) -> list[CacheGroup]:
        members: dict[str, list[CacheEntry]] = {}
        for entry in self._entries:
            members.setdefault(name_of[entry.entry_id], []).append(entry)
        groups = [
            CacheGroup(
                name=name,
                count=len(entries),
                size_bytes=sum(entry.size_bytes for entry in entries),
                last_accessed_at=max(entry.last_accessed_at for entry in entries),
            )
            for name, entries in members.items()
        ]
        return sorted(groups, key=lambda group: (-group.size_bytes, group.name))


@dataclass(frozen=True)
class CleanupCandidate:
    """An entry proposed for deletion and why."""

    entry: CacheEntry
    reason: str


class CleanupPolicy:
    """Selects the entries `make ci-cache-clean` proposes for deletion (design-i4 "CI builds", rule 7).

    Without a scope: entries written by a closed or merged pull request, and entries not used for the
    maximum age. With a scope: every index entry of that scope, so that its images are rebuilt from scratch;
    the shared layer blobs stay and age out.
    """

    def __init__(self, max_age_days: int, closed_pull_requests: frozenset[int], scope: str | None) -> None:
        """Take the age limit in days, the numbers of the closed pull requests and the optional scope."""
        if max_age_days < 0:
            raise CiCacheError(f"the maximum age must not be negative, got {max_age_days}")
        if scope is not None and not scope:
            raise CiCacheError("the scope must not be empty")
        self._max_age = timedelta(days=max_age_days)
        self._closed_pull_requests = closed_pull_requests
        self._scope = scope

    def select(self, inventory: CacheInventory, now: datetime) -> list[CleanupCandidate]:
        """Return the candidates in inventory order (largest first), each entry once."""
        candidates = []
        for entry in inventory.entries():
            reason = self._reason(entry, now)
            if reason is not None:
                candidates.append(CleanupCandidate(entry, reason))
        return candidates

    def _reason(self, entry: CacheEntry, now: datetime) -> str | None:
        if self._scope is not None:
            return f"scope {self._scope}" if entry.scope() == self._scope else None
        number = entry.pull_request_number()
        if number is not None and number in self._closed_pull_requests:
            return f"pull request #{number} closed"
        if entry.unused_since(now - self._max_age):
            return f"not used for {self._max_age.days} days"
        return None
