"""The warm-up of a push to a base branch: the toolchain images of the elements the push changed, no check."""

from __future__ import annotations

from dataclasses import dataclass

from plan_elements.element_list import ElementList
from plan_elements.git import CommandRunner
from plan_elements.plan import Plan

FULL = "full"
CHANGED = "changed"
NONE = "none"
NEW_BRANCH_REASON = "new branch: before is all zeros"
UNREACHABLE_REASON = "before is not an ancestor of after (forced push or unknown commit)"
UNMAPPED_REASON = "unmapped path"
CHANGED_REASON = "images of the changed elements"
NOTHING_REASON = "push changes need no image"
ZERO = "0"


@dataclass(frozen=True)
class WarmUp:
    """What a push builds: `full` (every image), `changed` (the images listed) or `none`, and why."""

    kind: str
    images: tuple[str, ...]
    reason: str
    paths: int


class PushPlanner:
    """Plans the warm-up of the push `before..after` from the list of elements."""

    def __init__(self, runner: CommandRunner, element_list: ElementList) -> None:
        """Take the runner of git commands and the list of elements."""
        self._runner = runner
        self._element_list = element_list

    def plan(self, before: str, after: str) -> WarmUp:
        """Return the warm-up; a new branch, an unreachable `before` or an unmapped path warm every image."""
        if before.strip(ZERO) == "":
            return self._full(NEW_BRANCH_REASON, 0)
        if not self._runner.succeeds(["git", "merge-base", "--is-ancestor", before, after]):
            return self._full(UNREACHABLE_REASON, 0)
        paths = list(dict.fromkeys(self._runner.run(["git", "diff", "--name-only", before, after])))
        plan = Plan(self._element_list.vocabulary, tuple(self._element_list.assign(path) for path in paths))
        if plan.unmapped():
            return self._full(UNMAPPED_REASON, len(paths))
        if not plan.images():
            return WarmUp(NONE, (), NOTHING_REASON, len(paths))
        return WarmUp(CHANGED, plan.images(), CHANGED_REASON, len(paths))

    def _full(self, reason: str, paths: int) -> WarmUp:
        return WarmUp(FULL, self._element_list.vocabulary.images, reason, paths)


class WarmUpRenderer:
    """`key=value` lines for `$GITHUB_OUTPUT` in every format: no check, no set."""

    def render(self, warm_up: WarmUp) -> list[str]:
        """Return warmup, images, reason and the number of changed paths."""
        return [
            f"warmup={warm_up.kind}",
            f"images={' '.join(warm_up.images)}",
            f"reason={warm_up.reason}",
            f"paths={warm_up.paths}",
        ]
