"""The names the list may use, and the shortcuts that expand to many of them."""

from __future__ import annotations

from dataclasses import dataclass

from plan_elements.errors import ElementListError

ALL = "all"
UNIT_CHECKS = "unit-checks"
UNIT_IMAGES = "unit-images"


@dataclass(frozen=True)
class Vocabulary:
    """Units, checks, images and sets of the repository, in their canonical order."""

    services: tuple[str, ...]
    tools_unit: str
    service_sets: tuple[str, ...]
    system_set: str
    extra_checks: tuple[str, ...]
    images: tuple[str, ...]

    @property
    def units(self) -> tuple[str, ...]:
        """Return the services and the tools."""
        return (*self.services, self.tools_unit)

    @property
    def sets(self) -> tuple[str, ...]:
        """Every acceptance set: the service sets, then the system set."""
        return (*self.service_sets, self.system_set)

    @property
    def unit_checks(self) -> tuple[str, ...]:
        """Lint and test of every unit and the boundaries of every service, in the canonical order."""
        return (
            *(f"lint-{unit}" for unit in self.units),
            *(f"test-{unit}" for unit in self.units),
            *(f"boundaries-{service}" for service in self.services),
        )

    @property
    def checks(self) -> tuple[str, ...]:
        """Every check in the canonical order: the unit checks, then the other checks."""
        return (*self.unit_checks, *self.extra_checks)

    def expand_checks(self, names: list[str]) -> frozenset[str]:
        """Return the checks the names stand for; an unknown name is an error."""
        chosen: set[str] = set()
        for name in names:
            if name == UNIT_CHECKS:
                chosen.update(self.unit_checks)
            else:
                chosen.add(self._known(name, self.checks, "check"))
        return frozenset(chosen)

    def expand_images(self, names: list[str]) -> frozenset[str]:
        """Return the images the names stand for; an unknown name is an error."""
        chosen: set[str] = set()
        for name in names:
            if name == ALL:
                chosen.update(self.images)
            elif name == UNIT_IMAGES:
                chosen.update(f"dev-{unit}" for unit in self.units)
            else:
                chosen.add(self._known(name, self.images, "image"))
        return frozenset(chosen)

    def expand_sets(self, names: list[str], placeholder: str) -> frozenset[str]:
        """Return the sets the names stand for; `placeholder` stays as it is, it is resolved per path."""
        chosen: set[str] = set()
        for name in names:
            if name == ALL:
                chosen.update(self.sets)
            elif name == placeholder:
                chosen.add(name)
            else:
                chosen.add(self._known(name, self.sets, "set"))
        return frozenset(chosen)

    def ordered_checks(self, chosen: frozenset[str]) -> tuple[str, ...]:
        """Return the chosen checks in the canonical order."""
        return tuple(check for check in self.checks if check in chosen)

    def ordered_images(self, chosen: frozenset[str]) -> tuple[str, ...]:
        """Return the chosen images in the canonical order."""
        return tuple(image for image in self.images if image in chosen)

    def ordered_sets(self, chosen: frozenset[str]) -> tuple[str, ...]:
        """Return the chosen sets in the canonical order."""
        return tuple(name for name in self.sets if name in chosen)

    @staticmethod
    def _known(name: str, known: tuple[str, ...], kind: str) -> str:
        if name not in known:
            raise ElementListError(f"unknown {kind} '{name}'")
        return name
