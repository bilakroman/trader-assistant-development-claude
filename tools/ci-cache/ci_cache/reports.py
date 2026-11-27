"""Renders the cache report and the cleanup listing."""

from __future__ import annotations

from datetime import datetime

from ci_cache.model import CacheEntry, CacheGroup, CacheInventory, CacheUsage, CleanupCandidate

BYTES_PER_MB = 1000**2
BYTES_PER_GB = 1000**3
# GitHub keeps 10 GB of caches per repository; the report warns from 8 GB on (design-i4 "CI builds", rule 6).
GITHUB_LIMIT_BYTES = 10 * BYTES_PER_GB
WARNING_BYTES = 8 * BYTES_PER_GB
LARGEST_ENTRIES = 10


class SizeFormat:
    """Human-readable sizes and times of the report."""

    def size(self, size_bytes: int) -> str:
        """Render a size in MB below one GB, in GB above."""
        if size_bytes < BYTES_PER_GB:
            return f"{size_bytes / BYTES_PER_MB:.1f} MB"
        return f"{size_bytes / BYTES_PER_GB:.2f} GB"

    def time(self, moment: datetime) -> str:
        """Render a time to the minute, in UTC as the API gives it."""
        return moment.strftime("%Y-%m-%d %H:%M")

    def usage(self, usage: CacheUsage) -> str:
        """Render the usage against GitHub's limit."""
        return (
            f"{self.size(usage.size_bytes)} of {self.size(GITHUB_LIMIT_BYTES)} in {usage.count} entries "
            f"(warning from {self.size(WARNING_BYTES)})"
        )


class TextReport:
    """The local report of `make ci-cache-report`: usage, groups by ref and by scope, the largest entries."""

    def __init__(self, sizes: SizeFormat) -> None:
        """Take the size format."""
        self._sizes = sizes

    def render(self, usage: CacheUsage, inventory: CacheInventory) -> str:
        """Return the report as plain text."""
        lines = [f"GitHub Actions cache: {self._sizes.usage(usage)}"]
        if usage.reaches(WARNING_BYTES):
            lines.append("WARNING: the cache usage has reached the warning level; see make ci-cache-clean")
        lines += self._groups("By ref", inventory.by_ref())
        lines += self._groups("By scope", inventory.by_scope())
        lines += [
            "",
            f"{LARGEST_ENTRIES} largest entries:",
            f"{'size':>10}  {'last used':16}  {'ref':24}  key",
        ]
        lines += [self._entry(entry) for entry in inventory.largest(LARGEST_ENTRIES)]
        return "\n".join(lines) + "\n"

    def _groups(self, title: str, groups: list[CacheGroup]) -> list[str]:
        lines = ["", f"{title}:", f"{'size':>10}  {'entries':>7}  {'last used':16}  name"]
        lines += [
            f"{self._sizes.size(group.size_bytes):>10}  {group.count:>7}  "
            f"{self._sizes.time(group.last_accessed_at):16}  {group.name}"
            for group in groups
        ]
        return lines

    def _entry(self, entry: CacheEntry) -> str:
        return (
            f"{self._sizes.size(entry.size_bytes):>10}  {self._sizes.time(entry.last_accessed_at):16}  "
            f"{entry.ref:24}  {entry.key}"
        )


class GithubReport:
    """The job summary section of every CI run: usage and the largest entries in Markdown.

    When the usage reaches the warning level, the first line is a workflow warning command; the workflow
    prints it as an annotation and leaves it out of the summary.
    """

    def __init__(self, sizes: SizeFormat) -> None:
        """Take the size format."""
        self._sizes = sizes

    def render(self, usage: CacheUsage, inventory: CacheInventory) -> str:
        """Return the warning command (if any) and the Markdown section."""
        lines = []
        if usage.reaches(WARNING_BYTES):
            lines.append(
                f"::warning title=CI cache::Actions cache usage {self._sizes.size(usage.size_bytes)} "
                f"has reached "
                f"{self._sizes.size(WARNING_BYTES)} of the {self._sizes.size(GITHUB_LIMIT_BYTES)} limit; "
                "see make ci-cache-report and make ci-cache-clean"
            )
        lines += [
            "## CI cache",
            "",
            f"Usage: {self._sizes.usage(usage)}.",
            "",
            "| size | last used (UTC) | ref | key |",
            "| ---: | --- | --- | --- |",
        ]
        lines += [
            f"| {self._sizes.size(entry.size_bytes)} | {self._sizes.time(entry.last_accessed_at)} "
            f"| `{entry.ref}` | `{entry.key}` |"
            for entry in inventory.largest(LARGEST_ENTRIES)
        ]
        return "\n".join(lines) + "\n"


class CleanupListing:
    """The listing of `make ci-cache-clean` and the selection file its deletion reads."""

    def __init__(self, sizes: SizeFormat) -> None:
        """Take the size format."""
        self._sizes = sizes

    def render(self, candidates: list[CleanupCandidate]) -> str:
        """Return the human-readable list of the candidates."""
        if not candidates:
            return "No cache entries to delete.\n"
        total = sum(candidate.entry.size_bytes for candidate in candidates)
        lines = [
            f"Cache entries to delete: {len(candidates)}, {self._sizes.size(total)}",
            f"{'id':>12}  {'size':>10}  {'last used':16}  {'reason':28}  {'ref':24}  key",
        ]
        lines += [
            f"{candidate.entry.entry_id:>12}  {self._sizes.size(candidate.entry.size_bytes):>10}  "
            f"{self._sizes.time(candidate.entry.last_accessed_at):16}  {candidate.reason:28}  "
            f"{candidate.entry.ref:24}  {candidate.entry.key}"
            for candidate in candidates
        ]
        return "\n".join(lines) + "\n"

    def selection(self, candidates: list[CleanupCandidate]) -> str:
        """Return the selection file: one `<id><TAB><key>` line per candidate."""
        return "".join(f"{candidate.entry.entry_id}\t{candidate.entry.key}\n" for candidate in candidates)
