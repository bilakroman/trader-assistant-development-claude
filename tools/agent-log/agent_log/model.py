"""One log entry and the rules of its parts."""

from dataclasses import dataclass
from datetime import datetime

TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


class RefusedInputError(Exception):
    """An input that would not give one well-formed entry."""


@dataclass(frozen=True)
class Field:
    """A non-blank, one-line, UTF-8 part of an entry."""

    name: str
    value: str

    def __post_init__(self) -> None:
        """Refuse a value that cannot be a part of a line."""
        if not self.value.strip():
            raise RefusedInputError(f"{self.name} is empty")
        # splitlines knows every line break, not only the newline; a trailing one changes the result too.
        if self.value.splitlines() != [self.value]:
            raise RefusedInputError(f"{self.name} has a line break")
        try:
            self.value.encode("utf-8")
        except UnicodeEncodeError:
            raise RefusedInputError(f"{self.name} is not valid UTF-8") from None


@dataclass(frozen=True)
class Entry:
    """Who decided or saw what; the time is added when the entry is written."""

    author: Field
    text: Field

    @classmethod
    def parse(cls, author: str, text: str) -> "Entry":
        """Check both parts."""
        return cls(Field("AUTHOR", author), Field("TEXT", text))

    def line(self, moment: datetime) -> str:
        """Format the entry as one line for the UTC ``moment``."""
        return f"{moment.strftime(TIME_FORMAT)} {self.author.value}: {self.text.value}\n"
