"""Path patterns of the list of elements."""

from __future__ import annotations

import re
from dataclasses import dataclass

SET_PLACEHOLDER = "{set}"


@dataclass(frozen=True)
class PathPattern:
    """A path pattern: `**` any directories, `*` within one segment, `{set}` the name of an acceptance set."""

    text: str
    regex: re.Pattern[str]

    @classmethod
    def compile(cls, text: str) -> PathPattern:
        """Translate the pattern into an anchored regular expression."""
        parts: list[str] = []
        position = 0
        while position < len(text):
            if text.startswith("**/", position):
                parts.append("(?:.*/)?")
                position += 3
            elif text.startswith("**", position):
                parts.append(".*")
                position += 2
            elif text.startswith(SET_PLACEHOLDER, position):
                parts.append("(?P<set>[^/]+)")
                position += len(SET_PLACEHOLDER)
            elif text[position] == "*":
                parts.append("[^/]*")
                position += 1
            else:
                parts.append(re.escape(text[position]))
                position += 1
        return cls(text, re.compile("".join(parts) + r"\Z"))

    def captured_set(self, path: str) -> str | None:
        """Return the `{set}` segment of a matching path ("" if none); None when it does not match."""
        match = self.regex.match(path)
        if match is None:
            return None
        return match.groupdict().get("set") or ""
