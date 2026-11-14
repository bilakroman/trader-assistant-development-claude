"""Value objects shared by the extractors, the rules and the scanner."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path

SOURCE_ROOT_DIRECTORY = "src"


class Layer(Enum):
    """The four layers every backend service is split into."""

    DOMAIN = "domain"
    APPLICATION = "application"
    ADAPTERS = "adapters"
    ENTRYPOINTS = "entrypoints"


class ImportKind(Enum):
    """Where an import points to."""

    STANDARD = "standard library"
    EXTERNAL = "external dependency"
    INTERNAL = "the service itself"


@dataclass(frozen=True)
class LayerLocation:
    """Layer a path belongs to, with the path prefix that identifies the layer root."""

    layer: Layer
    root: tuple[str, ...]

    @classmethod
    def of(cls, segments: tuple[str, ...]) -> LayerLocation | None:
        """Return the location of the first layer directory in `segments`, if any."""
        names = {layer.value: layer for layer in Layer}
        for index, segment in enumerate(segments):
            if segment in names:
                return cls(names[segment], segments[: index + 1])
        return None


@dataclass(frozen=True)
class ImportRef:
    """One import statement of a source file.

    `segments` is meaningful for INTERNAL imports only: the target path relative to the service
    root, without the leading `src`.
    """

    line: int
    raw: str
    kind: ImportKind
    segments: tuple[str, ...] = ()

    def location(self) -> LayerLocation | None:
        """Return the layer location of an internal import, `None` otherwise."""
        if self.kind is not ImportKind.INTERNAL:
            return None
        return LayerLocation.of(self.segments)


@dataclass(frozen=True)
class SourceFile:
    """A source file of a service with the directory segments that locate it."""

    path: Path
    segments: tuple[str, ...]

    def location(self) -> LayerLocation | None:
        """Return the layer this file lives in, `None` when it is outside every layer."""
        return LayerLocation.of(self.segments)


@dataclass(frozen=True)
class Violation:
    """A broken import rule."""

    path: Path
    line: int
    message: str

    def __str__(self) -> str:
        """Render as `path:line: message`, the format editors and CI understand."""
        return f"{self.path}:{self.line}: {self.message}"


def strip_source_root(segments: tuple[str, ...]) -> tuple[str, ...]:
    """Drop a leading `src` directory, which is a packaging detail, not an architecture layer."""
    if segments and segments[0] == SOURCE_ROOT_DIRECTORY:
        return segments[1:]
    return segments
