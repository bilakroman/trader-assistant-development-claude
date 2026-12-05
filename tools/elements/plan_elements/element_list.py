"""The ordered list of elements, its loader and the assignment of changed paths."""

from __future__ import annotations

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from plan_elements.errors import ElementListError
from plan_elements.model import UNKNOWN_ELEMENT, UNMAPPED_REASON, Assignment, Element
from plan_elements.pattern import SET_PLACEHOLDER, PathPattern
from plan_elements.vocabulary import ALL, UNIT_CHECKS, Vocabulary

ELEMENT_FIELDS = frozenset({"name", "paths", "checks", "images", "sets", "reason"})
VOCABULARY_FIELDS = frozenset(
    {"services", "tools_unit", "service_sets", "system_set", "extra_checks", "images"}
)
UNKNOWN_EXTRA_CHECKS = ("contracts", "compose-check")


@dataclass(frozen=True)
class ElementList:
    """Return the elements in the order of precedence; the first one that matches a path wins."""

    vocabulary: Vocabulary
    elements: tuple[Element, ...]

    def assign(self, path: str) -> Assignment:
        """Return the assignment of the path; a path no element covers needs everything (`unmapped path`)."""
        for element in self.elements:
            assignment = element.assignment_for(path, self.vocabulary.sets)
            if assignment is not None:
                return assignment
        return self._unknown(path)

    def _unknown(self, path: str) -> Assignment:
        vocabulary = self.vocabulary
        return Assignment(
            path,
            UNKNOWN_ELEMENT,
            UNMAPPED_REASON,
            vocabulary.expand_checks([UNIT_CHECKS, *UNKNOWN_EXTRA_CHECKS]),
            vocabulary.expand_images([ALL]),
            vocabulary.expand_sets([ALL], SET_PLACEHOLDER),
        )


class ElementListLoader:
    """Reads the list from TOML and validates it."""

    def load(self, path: Path) -> ElementList:
        """Read the file; a missing or malformed file is an ElementListError."""
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as error:
            raise ElementListError(f"cannot read {path}: {error}") from error
        return self.parse(text)

    def parse(self, text: str) -> ElementList:
        """Build the list from TOML text."""
        try:
            document = tomllib.loads(text)
        except tomllib.TOMLDecodeError as error:
            raise ElementListError(f"not valid TOML: {error}") from error
        vocabulary = self._vocabulary(document.get("vocabulary"))
        raw_elements = document.get("element")
        if not isinstance(raw_elements, list) or not raw_elements:
            raise ElementListError("the list has no [[element]]")
        elements = tuple(self._element(raw, vocabulary) for raw in raw_elements)
        names = [element.name for element in elements]
        duplicates = sorted({name for name in names if names.count(name) > 1})
        if duplicates:
            raise ElementListError(f"duplicate element name(s): {', '.join(duplicates)}")
        if UNKNOWN_ELEMENT in names:
            raise ElementListError(f"'{UNKNOWN_ELEMENT}' is applied by the reader, not listed")
        return ElementList(vocabulary, elements)

    def _vocabulary(self, raw: object) -> Vocabulary:
        if not isinstance(raw, dict):
            raise ElementListError("the list has no [vocabulary]")
        self._require_fields(raw, VOCABULARY_FIELDS, "vocabulary")
        return Vocabulary(
            services=tuple(self._strings(raw, "services", "vocabulary")),
            tools_unit=self._string(raw, "tools_unit", "vocabulary"),
            service_sets=tuple(self._strings(raw, "service_sets", "vocabulary")),
            system_set=self._string(raw, "system_set", "vocabulary"),
            extra_checks=tuple(self._strings(raw, "extra_checks", "vocabulary")),
            images=tuple(self._strings(raw, "images", "vocabulary")),
        )

    def _element(self, raw: object, vocabulary: Vocabulary) -> Element:
        if not isinstance(raw, dict):
            raise ElementListError("an [[element]] is not a table")
        self._require_fields(raw, ELEMENT_FIELDS, "element")
        name = self._string(raw, "name", "element")
        where = f"element '{name}'"
        paths = self._strings(raw, "paths", where)
        if not paths:
            raise ElementListError(f"{where}: no paths")
        try:
            return Element(
                name=name,
                patterns=tuple(PathPattern.compile(text) for text in paths),
                checks=vocabulary.expand_checks(self._strings(raw, "checks", where)),
                images=vocabulary.expand_images(self._strings(raw, "images", where)),
                sets=vocabulary.expand_sets(self._strings(raw, "sets", where), SET_PLACEHOLDER),
                reason=self._string(raw, "reason", where),
            )
        except ElementListError as error:
            raise ElementListError(f"{where}: {error}") from error

    @staticmethod
    def _require_fields(raw: Mapping[str, Any], fields: frozenset[str], where: str) -> None:
        missing = sorted(fields - raw.keys())
        if missing:
            raise ElementListError(f"{where}: missing field(s) {', '.join(missing)}")
        extra = sorted(raw.keys() - fields)
        if extra:
            raise ElementListError(f"{where}: unknown field(s) {', '.join(extra)}")

    @staticmethod
    def _string(raw: Mapping[str, Any], key: str, where: str) -> str:
        value = raw.get(key)
        if not isinstance(value, str) or not value:
            raise ElementListError(f"{where}: '{key}' must be a non-empty string")
        return value

    @staticmethod
    def _strings(raw: Mapping[str, Any], key: str, where: str) -> list[str]:
        value = raw.get(key)
        if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
            raise ElementListError(f"{where}: '{key}' must be a list of non-empty strings")
        return list(value)
