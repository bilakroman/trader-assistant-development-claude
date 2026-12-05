"""Output formats of a plan: text for people, JSON and `key=value` lines for CI."""

from __future__ import annotations

import json
from typing import Protocol

from plan_elements.plan import Plan

SHOWN_PATHS_PER_REASON = 3
NOTHING_REQUIRED = "nothing required"


class PlanRenderer(Protocol):
    """Turns a plan into output lines."""

    def render(self, plan: Plan) -> list[str]:
        """Return the lines to print."""
        ...


class TextRenderer:
    """Return the plan printed by `make elements-plan`."""

    def render(self, plan: Plan) -> list[str]:
        """Paths with their elements, then every check, image and set with its reasons."""
        lines = [f"elements plan: {len(plan.assignments)} changed path(s)"]
        for assignment in plan.assignments:
            lines.append(f"  {assignment.path} -> {assignment.element} ({assignment.reason})")
        lines += self._section("checks", plan.checks(), plan.reasons_of_checks())
        lines += self._section("images", plan.images(), plan.reasons_of_images())
        lines += self._section("sets", plan.sets(), plan.reasons_of_sets())
        if not (plan.checks() or plan.images() or plan.sets()):
            lines.append(NOTHING_REQUIRED)
        return lines

    def _section(self, title: str, names: tuple[str, ...], reasons: dict[str, list[str]]) -> list[str]:
        lines = [f"{title}: {' '.join(names) if names else 'none'}"]
        for reason, paths in reasons.items():
            lines.append(f"    - {reason}: {self._sample(paths)}")
        return lines

    @staticmethod
    def _sample(paths: list[str]) -> str:
        shown = ", ".join(paths[:SHOWN_PATHS_PER_REASON])
        rest = len(paths) - SHOWN_PATHS_PER_REASON
        return f"{shown} (+{rest} more)" if rest > 0 else shown


class JsonRenderer:
    """Return the plan as one JSON document."""

    def render(self, plan: Plan) -> list[str]:
        """One line: paths, checks, images, sets with reasons, `unmapped`, `nothing`."""
        document = {
            "paths": [{"path": a.path, "element": a.element, "reason": a.reason} for a in plan.assignments],
            "checks": [{"name": n, "reasons": plan.reasons_of_check(n)} for n in plan.checks()],
            "images": [{"name": n, "reasons": plan.reasons_of_image(n)} for n in plan.images()],
            "sets": [{"name": n, "reasons": plan.reasons_of_set(n)} for n in plan.sets()],
            "unmapped": plan.unmapped(),
            "nothing": not (plan.checks() or plan.images() or plan.sets()),
        }
        return [json.dumps(document, sort_keys=True)]


class GithubRenderer:
    """`key=value` lines for `$GITHUB_OUTPUT`: names separated by spaces."""

    def render(self, plan: Plan) -> list[str]:
        """Return checks, images, sets, unmapped and nothing."""
        return [
            f"checks={' '.join(plan.checks())}",
            f"images={' '.join(plan.images())}",
            f"sets={' '.join(plan.sets())}",
            f"unmapped={str(plan.unmapped()).lower()}",
            f"nothing={str(not (plan.checks() or plan.images() or plan.sets())).lower()}",
        ]
