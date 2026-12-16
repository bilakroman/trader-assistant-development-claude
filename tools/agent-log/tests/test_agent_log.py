"""The log tool: the tool sets the time, one entry is one line, nothing is lost (AC-I9-02, NC-I9-04)."""

import io
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from agent_log.cli import Application
from agent_log.clock import SystemClock
from agent_log.files import LogFile
from agent_log.model import Entry, Field, RefusedInputError

TOOL_DIR = Path(__file__).resolve().parents[1]
MOMENT = datetime(2026, 1, 2, 3, 4, 5, 999999, tzinfo=UTC)
LINE = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ (?P<author>\S+): (?P<text>.*)")


class FixedClock:
    def now(self) -> datetime:
        return MOMENT


def run(environment: dict[str, str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = Application(environment, FixedClock(), out, err).run()
    return code, out.getvalue(), err.getvalue()


def variables(log: str, author: str = "lead", text: str = "decided") -> dict[str, str]:
    return {"AGENT_LOG_LOG": log, "AGENT_LOG_AUTHOR": author, "AGENT_LOG_TEXT": text}


class TestEntry:
    def test_line_has_the_time_the_author_and_the_text_as_written(self) -> None:
        entry = Entry.parse("T-I9-01-1", """say "no" to $HOME, `x`: done """)

        line = entry.line(MOMENT)

        assert line == """2026-01-02T03:04:05Z T-I9-01-1: say "no" to $HOME, `x`: done \n"""

    @pytest.mark.parametrize("value", ["", "  \t"])
    def test_blank_value_is_refused(self, value: str) -> None:
        with pytest.raises(RefusedInputError, match="TEXT is empty"):
            Field("TEXT", value)

    @pytest.mark.parametrize("value", ["a\nb", "a\n", "\nb", "a\rb", "a\u2028b", "a\x0cb"])
    def test_line_break_is_refused(self, value: str) -> None:
        with pytest.raises(RefusedInputError, match="TEXT has a line break"):
            Field("TEXT", value)

    def test_text_that_is_not_utf8_is_refused(self) -> None:
        with pytest.raises(RefusedInputError, match="not valid UTF-8"):
            Field("TEXT", "a\udcff")


class TestLogFile:
    def test_entries_are_appended_and_missing_directories_created(self, tmp_path: Path) -> None:
        log = LogFile(tmp_path / "a" / "b" / "decisions.md")

        log.append(Entry.parse("lead", "one"), FixedClock())
        log.append(Entry.parse("lead", "two"), FixedClock())

        assert (tmp_path / "a" / "b" / "decisions.md").read_text() == (
            "2026-01-02T03:04:05Z lead: one\n2026-01-02T03:04:05Z lead: two\n"
        )

    def test_an_unfinished_last_line_is_ended_first(self, tmp_path: Path) -> None:
        path = tmp_path / "log"
        path.write_text("by hand")

        LogFile(path).append(Entry.parse("lead", "next"), FixedClock())

        assert path.read_text() == "by hand\n2026-01-02T03:04:05Z lead: next\n"


class TestSystemClock:
    def test_time_is_in_utc(self) -> None:
        assert SystemClock().now().tzinfo == UTC


class TestApplication:
    def test_relative_log_is_under_the_root(self, tmp_path: Path) -> None:
        code, out, _ = run(variables("reports/x.md") | {"AGENT_LOG_ROOT": str(tmp_path)})

        assert code == 0
        assert out == f"agent-log: written to {tmp_path}/reports/x.md\n"
        assert (tmp_path / "reports" / "x.md").read_text() == "2026-01-02T03:04:05Z lead: decided\n"

    def test_absolute_log_ignores_the_root(self, tmp_path: Path) -> None:
        code, _, _ = run(variables(str(tmp_path / "log")) | {"AGENT_LOG_ROOT": "/nonexistent"})

        assert code == 0
        assert (tmp_path / "log").exists()

    @pytest.mark.parametrize(
        ("author", "text", "reason"),
        [
            ("lead", "", "TEXT is empty"),
            ("lead", "a\nb", "TEXT has a line break"),
            ("", "t", "AUTHOR is empty"),
            ("a\nb", "t", "AUTHOR has a line break"),
        ],
    )
    def test_refused_input_leaves_the_file_unchanged(
        self, tmp_path: Path, author: str, text: str, reason: str
    ) -> None:
        log = tmp_path / "log"
        log.write_text("kept\n")

        code, out, err = run(variables(str(log), author, text))

        assert (code, out, err) == (2, "", f"agent-log: refused: {reason}\n")
        assert log.read_text() == "kept\n"

    def test_no_log_is_refused(self) -> None:
        code, _, err = run(variables(""))

        assert code == 2
        assert "LOG is empty" in err

    def test_unwritable_log_is_reported(self, tmp_path: Path) -> None:
        code, _, err = run(variables(str(tmp_path)))

        assert code == 1
        assert err.startswith("agent-log: not written: ")


class TestProcesses:
    def test_entries_written_at_the_same_time_are_neither_lost_nor_mixed(self, tmp_path: Path) -> None:
        log = tmp_path / "log"
        writers, entries, filler = 8, 25, "x" * 20000
        loop = (
            "import io, os, sys\n"
            "from agent_log.cli import Application\n"
            f"for number in range({entries}):\n"
            "    os.environ['AGENT_LOG_TEXT'] = f'{number} ' + os.environ['FILLER']\n"
            "    if Application.for_host(io.StringIO(), sys.stderr).run():\n"
            "        sys.exit(1)\n"
        )
        environment = os.environ | {"PYTHONPATH": str(TOOL_DIR), "AGENT_LOG_LOG": str(log), "FILLER": filler}

        processes = [
            subprocess.Popen(
                [sys.executable, "-c", loop], env=environment | {"AGENT_LOG_AUTHOR": f"w{writer}"}
            )
            for writer in range(writers)
        ]
        codes = [process.wait(timeout=60) for process in processes]

        assert codes == [0] * writers
        matches = [LINE.fullmatch(line) for line in log.read_text().splitlines()]
        written = sorted((match["author"], match["text"]) for match in matches if match)
        assert len(matches) == writers * entries
        assert written == sorted(
            (f"w{writer}", f"{number} {filler}") for writer in range(writers) for number in range(entries)
        )

    def test_the_module_takes_no_time_from_the_caller(self, tmp_path: Path) -> None:
        log = tmp_path / "log"
        environment = os.environ | {"PYTHONPATH": str(TOOL_DIR)} | variables(str(log))
        before = datetime.now(UTC).replace(microsecond=0)

        subprocess.run(
            [sys.executable, "-m", "agent_log", "--time", "2000-01-01T00:00:00Z"],
            env=environment | {"AGENT_LOG_TIME": "2000-01-01T00:00:00Z"},
            check=True,
            timeout=60,
        )

        written = datetime.fromisoformat(log.read_text().split()[0])
        assert before <= written <= datetime.now(UTC)
