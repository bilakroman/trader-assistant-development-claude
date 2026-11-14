"""The two import rules of docs/design.md, "Service structure"."""

from __future__ import annotations

from abc import ABC, abstractmethod

from boundaries.model import ImportKind, ImportRef, Layer, SourceFile, Violation


class ImportRule(ABC):
    """A rule that applies to the imports of files of one layer."""

    @abstractmethod
    def applies_to(self, source: SourceFile) -> bool:
        """Tell whether the rule governs the imports of `source`."""

    @abstractmethod
    def check(self, source: SourceFile, ref: ImportRef) -> Violation | None:
        """Return a violation if `ref` breaks the rule."""


class DomainIsolationRule(ImportRule):
    """`domain/` imports only the standard library and the service's own `domain/` package."""

    def applies_to(self, source: SourceFile) -> bool:
        """Apply to files located in a `domain` directory."""
        location = source.location()
        return location is not None and location.layer is Layer.DOMAIN

    def check(self, source: SourceFile, ref: ImportRef) -> Violation | None:
        """Reject every import that is neither standard library nor inside the same domain root."""
        if ref.kind is ImportKind.STANDARD:
            return None
        own = source.location()
        target = ref.location()
        if own is not None and target is not None and target.root == own.root:
            return None
        return Violation(
            source.path,
            ref.line,
            f"domain must not import '{ref.raw}' ({ref.kind.value}); "
            "allowed: standard library and the service's own domain package",
        )


class ApplicationInwardRule(ImportRule):
    """`application/` must not import `adapters/` or `entrypoints/`."""

    FORBIDDEN = frozenset({Layer.ADAPTERS, Layer.ENTRYPOINTS})

    def applies_to(self, source: SourceFile) -> bool:
        """Apply to files located in an `application` directory."""
        location = source.location()
        return location is not None and location.layer is Layer.APPLICATION

    def check(self, source: SourceFile, ref: ImportRef) -> Violation | None:
        """Reject imports that point into an outer layer."""
        target = ref.location()
        if target is None or target.layer not in self.FORBIDDEN:
            return None
        return Violation(
            source.path,
            ref.line,
            f"application must not import '{ref.raw}' ({target.layer.value} is an outer layer)",
        )
