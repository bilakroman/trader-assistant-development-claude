"""Which containers `make dev-up SERVICES=...` recreates on a stack that already has them."""

from collections.abc import Iterable

from devstack.registry import SHARED_SERVICES


class RestartPlan:
    """The named services that have a container are recreated; dependencies and shared services never are."""

    def __init__(self, existing: Iterable[str]) -> None:
        """Take the services that have a container, running or stopped."""
        self._existing = frozenset(existing)

    def recreated(self, named: Iterable[str]) -> list[str]:
        """Return the services to recreate among the `named` ones, sorted.

        A service without a container is left out: the plain start creates it.
        """
        return sorted((set(named) & self._existing) - SHARED_SERVICES)
