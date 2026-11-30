from __future__ import annotations

import io
import json
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from agent_status.analysis import DEFAULT_ERROR_PATTERN, StatusAnalyzer, Thresholds
from agent_status.cli import EXIT_ALERTS, EXIT_ERROR, EXIT_OK, Application
from agent_status.host import ProcOutputProbe
from agent_status.model import (
    AgentKind,
    AgentSnapshot,
    AgentState,
    BackgroundTask,
    PlanProgress,
    TaskEnd,
    TaskKind,
    TaskOutcome,
    TurnState,
)
from agent_status.plans import ALL_DONE, PlanParser, PlanStore
from agent_status.report import DurationFormatter, LineRenderer, TextRenderer
from agent_status.sessions import TranscriptStore
from agent_status.transcripts import TranscriptParser

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
OUTPUT = Path("/tmp/session/tasks/b1.output")


class FixedClock:
    def __init__(self, now: datetime) -> None:
        self._now = now

    def now(self) -> datetime:
        return self._now


class FakeProbe:
    def __init__(self, alive: bool, last_write: datetime | None, lines: list[str]) -> None:
        self._alive = alive
        self._last_write = last_write
        self._lines = lines

    def is_written(self, path: Path) -> bool:
        return self._alive

    def last_write(self, path: Path) -> datetime | None:
        return self._last_write

    def tail(self, path: Path) -> list[str]:
        return self._lines


def stamp(minutes_ago: float) -> str:
    return (NOW - timedelta(minutes=minutes_ago)).isoformat().replace("+00:00", "Z")


def tool_use(minutes_ago: float, use_id: str, name: str, tool_input: dict[str, object]) -> str:
    content = [{"type": "tool_use", "id": use_id, "name": name, "input": tool_input}]
    return json.dumps({"type": "assistant", "timestamp": stamp(minutes_ago), "message": {"content": content}})


def tool_result(
    minutes_ago: float, use_id: str, text: str, result: dict[str, object], **extra: object
) -> str:
    content = [{"type": "tool_result", "tool_use_id": use_id, "content": text}]
    entry: dict[str, object] = {
        "type": "user",
        "timestamp": stamp(minutes_ago),
        "message": {"content": content},
    }
    entry["toolUseResult"] = result
    entry.update(extra)
    return json.dumps(entry)


def reply(minutes_ago: float, text: str) -> str:
    content = [{"type": "text", "text": text}]
    return json.dumps({"type": "assistant", "timestamp": stamp(minutes_ago), "message": {"content": content}})


def notice(task_id: str, status: str, summary: str) -> str:
    return (
        f"<task-notification>\n<task-id>{task_id}</task-id>\n<status>{status}</status>\n"
        f"<summary>{summary}</summary>\n</task-notification>"
    )


def background_command(minutes_ago: float) -> list[str]:
    started = f"Command running in background with ID: b1. Output is being written to: {OUTPUT}. You will"
    return [
        tool_use(minutes_ago, "u1", "Bash", {"command": "make acceptance", "description": "Run the set"}),
        tool_result(minutes_ago, "u1", started, {"backgroundTaskId": "b1"}),
    ]


def thresholds() -> Thresholds:
    return Thresholds(600, 900, 120, 1800, re.compile(DEFAULT_ERROR_PATTERN))


def snapshot(
    turn: TurnState,
    tasks: tuple[BackgroundTask, ...] = (),
    kind: AgentKind = AgentKind.SUBAGENT,
    age: float = 1,
) -> AgentSnapshot:
    return AgentSnapshot("a1", "worker", kind, NOW - timedelta(minutes=age), "Bash: x", turn, tasks, None)


def command_task(end: TaskEnd | None = None) -> BackgroundTask:
    return BackgroundTask(
        "b1", TaskKind.COMMAND, "Bash: Run the set", OUTPUT, NOW - timedelta(minutes=30), end, None
    )


def analyze(agent: AgentSnapshot, probe: FakeProbe) -> tuple[AgentState, list[str]]:
    report = StatusAnalyzer(FixedClock(NOW), probe, thresholds()).analyze([agent], [])
    return report.agents[0].state, [finding.code for finding in report.findings]


# Transcript parser


def test_parser_registers_background_command_with_output_file() -> None:
    parsed = TranscriptParser().parse([*background_command(5), reply(5, "waiting")])

    assert parsed.turn_state is TurnState.TURN_ENDED
    assert parsed.tasks[0].output_file == OUTPUT
    assert parsed.tasks[0].is_running


def test_parser_ends_task_on_notice_queued_as_attachment() -> None:
    attachment = {"type": "queued_command", "prompt": notice("b1", "failed", "failed with exit code 2")}
    lines = [
        *background_command(5),
        json.dumps({"type": "attachment", "timestamp": stamp(1), "attachment": attachment}),
    ]

    parsed = TranscriptParser().parse(lines)

    end = parsed.tasks[0].end
    assert end is not None and end.outcome is TaskOutcome.FAILED


def test_parser_sets_monitor_expiry_from_timeout() -> None:
    lines = [
        tool_use(10, "m1", "Monitor", {"description": "watch", "command": "tail -F x"}),
        tool_result(10, "m1", "Monitor started", {"taskId": "m1t", "timeoutMs": 60000}),
    ]

    task = TranscriptParser().parse(lines).tasks[0]

    assert task.kind is TaskKind.MONITOR
    assert not task.is_running_at(NOW)


def test_parser_treats_tool_result_as_model_turn() -> None:
    lines = [tool_use(3, "u1", "Bash", {"command": "ls"}), tool_result(3, "u1", "ok", {})]

    assert TranscriptParser().parse(lines).turn_state is TurnState.MODEL_TURN


def test_parser_treats_handback_as_end_of_turn() -> None:
    lines = [tool_use(3, "h1", "SubagentHandback", {}), tool_result(3, "h1", "ok", {}, toolEndsTurn=True)]

    assert TranscriptParser().parse(lines).turn_state is TurnState.TURN_ENDED


def test_parser_records_subagent_failure() -> None:
    text = notice("a9", "failed", 'Agent "worker" failed: limit')
    lines = [json.dumps({"type": "user", "timestamp": stamp(1), "message": {"content": text}})]

    assert TranscriptParser().parse(lines).subagent_failures["a9"][1].startswith('Agent "worker" failed')


def test_parser_skips_broken_lines() -> None:
    parsed = TranscriptParser().parse(["{not json", reply(2, "done")])

    assert parsed.last_action == "reply: done"


# Analyzer


def test_running_task_without_output_for_long_is_stalled() -> None:
    agent = snapshot(TurnState.TURN_ENDED, (command_task(),))

    state, codes = analyze(agent, FakeProbe(True, NOW - timedelta(minutes=20), []))

    assert state is AgentState.WAITING
    assert codes == ["STALLED"]


def test_waiting_agent_whose_process_died_is_reported() -> None:
    agent = snapshot(TurnState.TURN_ENDED, (command_task(),))

    _, codes = analyze(agent, FakeProbe(False, NOW - timedelta(minutes=5), []))

    assert codes == ["WAITING-ON-DEAD"]


def test_error_line_in_running_output_is_a_warning() -> None:
    agent = snapshot(TurnState.TURN_ENDED, (command_task(),))

    _, codes = analyze(agent, FakeProbe(True, NOW, ["step 3", "FAILED test_login"]))

    assert codes == ["ERROR-IN-OUTPUT"]


def test_exit_zero_with_error_lines_is_suspicious() -> None:
    end = TaskEnd(
        NOW - timedelta(minutes=2), TaskOutcome.COMPLETED, 'Background command "x" completed (exit code 0)'
    )
    agent = snapshot(TurnState.MODEL_TURN, (command_task(end),))

    _, codes = analyze(agent, FakeProbe(False, NOW, ["Traceback (most recent call last):"]))

    assert codes == ["SUSPICIOUS-SUCCESS"]


def test_model_silent_after_tool_result_is_no_response() -> None:
    state, codes = analyze(snapshot(TurnState.MODEL_TURN, age=20), FakeProbe(False, None, []))

    assert state is AgentState.THINKING
    assert codes == ["NO-RESPONSE"]


def test_finished_subagent_with_live_process_is_a_leftover() -> None:
    agent = snapshot(TurnState.TURN_ENDED, (command_task(TaskEnd(NOW, TaskOutcome.STOPPED, "stopped")),))

    state, codes = analyze(agent, FakeProbe(True, NOW, []))

    assert state is AgentState.FINISHED
    assert codes == ["LEFTOVER"]


def test_failed_subagent_is_an_alert() -> None:
    agent = AgentSnapshot("a1", "worker", AgentKind.SUBAGENT, NOW, "x", TurnState.MODEL_TURN, (), "limit")

    state, codes = analyze(agent, FakeProbe(False, None, []))

    assert state is AgentState.FAILED
    assert codes == ["AGENT-FAILED"]


def test_idle_lead_without_tasks_has_no_findings() -> None:
    state, codes = analyze(snapshot(TurnState.TURN_ENDED, kind=AgentKind.LEAD), FakeProbe(False, None, []))

    assert state is AgentState.IDLE
    assert codes == []


def test_thresholds_must_be_positive() -> None:
    with pytest.raises(ValueError):
        Thresholds(0, 1, 1, 1, re.compile("x"))


def test_report_keeps_only_plans_with_open_steps() -> None:
    plans = [PlanProgress("done", 2, 2, ALL_DONE, NOW), PlanProgress("open", 1, 2, "2. merge", NOW)]

    report = StatusAnalyzer(FixedClock(NOW), FakeProbe(False, None, []), thresholds()).analyze([], plans)

    assert [plan.name for plan in report.plans] == ["open"]


# Plans


def test_plan_parser_finds_first_open_step() -> None:
    text = "# Plan\n- [x] 1. read\n- [ ] 2. build\n- [ ] 3. merge\n"

    progress = PlanParser().parse("T-1", text, NOW)

    assert progress == PlanProgress("T-1", 1, 3, "2. build", NOW)


def test_plan_parser_ignores_files_without_steps() -> None:
    assert PlanParser().parse("notes", "# nothing\n", NOW) is None


def test_plan_store_prefers_newest_copy(tmp_path: Path) -> None:
    old_root, new_root = tmp_path / "main", tmp_path / "worktree"
    for root, text, age in ((old_root, "- [ ] 1. old\n", 60), (new_root, "- [x] 1. old\n- [ ] 2. new\n", 1)):
        (root / "plans").mkdir(parents=True)
        plan = root / "plans" / "T-1.md"
        plan.write_text(text)
        moment = (NOW - timedelta(minutes=age)).timestamp()
        os.utime(plan, (moment, moment))

    plans = PlanStore([old_root, new_root], PlanParser(), FixedClock(NOW), timedelta(hours=6)).plans()

    assert [plan.current_step for plan in plans] == ["2. new"]


# Sessions


def test_transcript_store_links_subagent_and_failure(tmp_path: Path) -> None:
    lead_lines = [
        json.dumps(
            {
                "type": "user",
                "timestamp": stamp(1),
                "message": {"content": notice("a1", "failed", 'Agent "w" failed')},
            }
        )
    ]
    (tmp_path / "s1.jsonl").write_text("\n".join(lead_lines) + "\n")
    subagents = tmp_path / "s1" / "subagents"
    subagents.mkdir(parents=True)
    (subagents / "agent-a1.jsonl").write_text(reply(5, "working") + "\n")
    (subagents / "agent-a1.meta.json").write_text(json.dumps({"description": "T-1 worker"}))
    clock = FixedClock(datetime.now(tz=UTC))

    agents = TranscriptStore(tmp_path, TranscriptParser(), clock, timedelta(hours=1)).agents()

    assert [(agent.kind, agent.label.strip()) for agent in agents] == [
        (AgentKind.LEAD, "lead s1"),
        (AgentKind.SUBAGENT, "└ T-1 worker"),
    ]
    assert agents[1].failure == 'Agent "w" failed'


# Host probe


def test_proc_probe_sees_file_held_open(tmp_path: Path) -> None:
    output = tmp_path / "b1.output"
    output.write_text("line 1\nline 2\n")
    descriptors = tmp_path / "proc" / "123" / "fd"
    descriptors.mkdir(parents=True)
    (descriptors / "1").symlink_to(output)
    (tmp_path / "proc" / "self").mkdir()

    probe = ProcOutputProbe(tmp_path / "proc")

    assert probe.is_written(output)
    assert not probe.is_written(tmp_path / "other.output")
    assert probe.tail(output) == ["line 1", "line 2"]


# Rendering and command line


def test_duration_formatter() -> None:
    formatter = DurationFormatter()

    assert [formatter.format(value) for value in (None, 45, 720, 11100)] == ["-", "45s", "12m", "3h05m"]


def test_line_renderer_names_alerts() -> None:
    agent = snapshot(TurnState.TURN_ENDED, (command_task(),))
    report = StatusAnalyzer(
        FixedClock(NOW), FakeProbe(True, NOW - timedelta(hours=1), []), thresholds()
    ).analyze([agent], [])

    assert LineRenderer().render(report) == "agents: 1 waiting | tasks: 1 running | ALERT 1 STALLED"
    assert "STALLED" in TextRenderer(DurationFormatter()).render(report)


def test_application_exit_codes(tmp_path: Path) -> None:
    (tmp_path / "s1.jsonl").write_text(reply(1, "hello") + "\n")
    stdout, stderr = io.StringIO(), io.StringIO()
    application = Application(FixedClock(datetime.now(tz=UTC)), FakeProbe(False, None, []), stdout, stderr)

    assert application.run(["--repo", str(tmp_path), "--transcripts", str(tmp_path), "--line"]) == EXIT_OK
    assert stdout.getvalue() == "agents: 1 idle | tasks: 0 running\n"
    assert application.run(["--transcripts", str(tmp_path / "missing")]) == EXIT_ERROR


def test_application_returns_alert_code(tmp_path: Path) -> None:
    lines = [tool_use(30, "u1", "Bash", {"command": "ls"}), tool_result(30, "u1", "ok", {})]
    (tmp_path / "s1.jsonl").write_text("\n".join(lines) + "\n")
    clock = FixedClock(NOW)
    os.utime(tmp_path / "s1.jsonl", (NOW.timestamp(), NOW.timestamp()))
    application = Application(clock, FakeProbe(False, None, []), io.StringIO(), io.StringIO())

    assert application.run(["--repo", str(tmp_path), "--transcripts", str(tmp_path)]) == EXIT_ALERTS
