"""Elements of the project and what a change of them needs."""

from __future__ import annotations

from dataclasses import dataclass

from plan_elements.pattern import SET_PLACEHOLDER, PathPattern

UNMAPPED_REASON = "unmapped path"
UNKNOWN_ELEMENT = "unknown"


@dataclass(frozen=True)
class Assignment:
    """What one changed path needs: its element, the reason and the checks, images and sets."""

    path: str
    element: str
    reason: str
    checks: frozenset[str]
    images: frozenset[str]
    sets: frozenset[str]


@dataclass(frozen=True)
class Element:
    """An element of the project: the paths it covers and the checks, images and sets they need."""

    name: str
    patterns: tuple[PathPattern, ...]
    checks: frozenset[str]
    images: frozenset[str]
    sets: frozenset[str]
    reason: str

    def assignment_for(self, path: str, known_sets: tuple[str, ...]) -> Assignment | None:
        """Return the assignment when a pattern matches the path (`{set}` must be a known set), else None."""
        for pattern in self.patterns:
            captured = pattern.captured_set(path)
            if captured is None or (captured and captured not in known_sets):
                continue
            chosen = frozenset(captured if name == SET_PLACEHOLDER else name for name in self.sets)
            return Assignment(
                path,
                self.name,
                self.reason.replace(SET_PLACEHOLDER, captured),
                self.checks,
                self.images,
                chosen,
            )
        return None
