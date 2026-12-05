"""The plan of a change: the assignments of its paths and the totals with their reasons."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from plan_elements.model import UNKNOWN_ELEMENT, Assignment
from plan_elements.vocabulary import Vocabulary


@dataclass(frozen=True)
class Plan:
    """Return the checks, images and sets a change needs, each with the reasons behind it."""

    vocabulary: Vocabulary
    assignments: tuple[Assignment, ...]

    def checks(self) -> tuple[str, ...]:
        """Return the required checks in the canonical order."""
        return self.vocabulary.ordered_checks(frozenset().union(*(a.checks for a in self.assignments)))

    def images(self) -> tuple[str, ...]:
        """Return the required images in the canonical order."""
        return self.vocabulary.ordered_images(frozenset().union(*(a.images for a in self.assignments)))

    def sets(self) -> tuple[str, ...]:
        """Return the required acceptance sets in the canonical order."""
        return self.vocabulary.ordered_sets(frozenset().union(*(a.sets for a in self.assignments)))

    def unmapped(self) -> bool:
        """Whether a path no element covers is in the change."""
        return any(a.element == UNKNOWN_ELEMENT for a in self.assignments)

    def reasons_of_check(self, name: str) -> dict[str, list[str]]:
        """Map each reason to its paths for one check."""
        return self._reasons(lambda a: name in a.checks)

    def reasons_of_image(self, name: str) -> dict[str, list[str]]:
        """Map each reason to its paths for one image."""
        return self._reasons(lambda a: name in a.images)

    def reasons_of_set(self, name: str) -> dict[str, list[str]]:
        """Map each reason to its paths for one set."""
        return self._reasons(lambda a: name in a.sets)

    def _reasons(self, wanted: Callable[[Assignment], bool]) -> dict[str, list[str]]:
        reasons: dict[str, list[str]] = {}
        for assignment in self.assignments:
            if wanted(assignment):
                reasons.setdefault(assignment.reason, []).append(assignment.path)
        return reasons

    def reasons_of_checks(self) -> dict[str, list[str]]:
        """Map each reason to its paths for all checks together."""
        return self._reasons(lambda a: bool(a.checks))

    def reasons_of_images(self) -> dict[str, list[str]]:
        """Map each reason to its paths for all images together."""
        return self._reasons(lambda a: bool(a.images))

    def reasons_of_sets(self) -> dict[str, list[str]]:
        """Map each reason to its paths for all sets together."""
        return self._reasons(lambda a: bool(a.sets))
