"""Rules that turn agent snapshots into shown states and findings (stalled, dead, failed, suspicious)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from agent_status.model import (
    AgentKind,
    AgentSnapshot,
    AgentState,
    AgentView,
    BackgroundTask,
    Finding,
    PlanProgress,
    Severity,
    StatusReport,
    TaskKind,
    TaskOutcome,
    TaskView,
    TurnState,
)
from agent_status.ports import Clock, OutputProbe

DEFAULT_ERROR_PATTERN = (
    r"\bERROR\b|\bFAIL(ED)?\b|\bError:|Traceback \(most recent call last\)|\bpanic:|\bfatal:|\bException\b"
)
SECONDS_PER_MINUTE = 60
SUCCESS_SUMMARY = "exit code 0"
LINE_WIDTH = 100


@dataclass(frozen=True)
class Thresholds:
    """When something counts as stuck. All values in seconds."""

    quiet: float
    no_response: float
    dead_grace: float
    recent: float
    error_pattern: re.Pattern[str]

    def __post_init__(self) -> None:
        """Reject thresholds that are not positive."""
        if min(self.quiet, self.no_response, self.dead_grace, self.recent) <= 0:
            raise ValueError("thresholds must be positive")


class StatusAnalyzer:
    """Applies the rules to the agents and plans of one moment."""

    def __init__(self, clock: Clock, probe: OutputProbe, thresholds: Thresholds) -> None:
        """Take the clock, the output probe and the thresholds."""
        self._clock = clock
        self._probe = probe
        self._thresholds = thresholds

    def analyze(self, agents: list[AgentSnapshot], plans: list[PlanProgress]) -> StatusReport:
        """Return the report: states, tasks worth showing, plans with open steps and findings."""
        now = self._clock.now()
        views: list[AgentView] = []
        tasks: list[TaskView] = []
        findings: list[Finding] = []
        for agent in agents:
            state = self._state_of(agent, now)
            views.append(
                AgentView(agent.label, state, self._age(now, agent.last_event_at), agent.last_action)
            )
            findings.extend(self._agent_findings(now, agent, state))
            for task in agent.tasks:
                view = self._view_of(now, agent.label, task)
                if state.is_done:
                    findings.extend(self._leftover(view))
                    if view.process_alive:
                        tasks.append(view)
                elif self._worth_showing(now, view):
                    tasks.append(view)
                    findings.extend(self._task_findings(view, state))
        findings.sort(key=lambda finding: finding.severity is not Severity.ALERT)
        open_plans = tuple(plan for plan in plans if plan.done < plan.total)
        return StatusReport(now, tuple(views), tuple(tasks), open_plans, tuple(findings))

    @staticmethod
    def _state_of(agent: AgentSnapshot, now: datetime) -> AgentState:
        if agent.failure is not None:
            return AgentState.FAILED
        if agent.turn_state is TurnState.TOOL_RUNNING:
            return AgentState.WORKING
        if agent.turn_state is TurnState.MODEL_TURN:
            return AgentState.THINKING
        if agent.running_tasks(now):
            return AgentState.WAITING
        return AgentState.FINISHED if agent.kind is AgentKind.SUBAGENT else AgentState.IDLE

    def _agent_findings(self, now: datetime, agent: AgentSnapshot, state: AgentState) -> list[Finding]:
        if state is AgentState.FAILED:
            return [Finding(Severity.ALERT, "AGENT-FAILED", agent.label, str(agent.failure))]
        age = self._age(now, agent.last_event_at)
        if state is AgentState.THINKING and age > self._thresholds.no_response:
            message = (
                f"no answer of the model for {self._minutes(age)} after a tool result or notice "
                "(usage limit, API error or closed session?)"
            )
            return [Finding(Severity.ALERT, "NO-RESPONSE", agent.label, message)]
        return []

    def _worth_showing(self, now: datetime, view: TaskView) -> bool:
        if view.running:
            return True
        task = view.task
        ended_at = task.end.at if task.end is not None else task.expires_at
        return ended_at is not None and self._age(now, ended_at) <= self._thresholds.recent

    def _view_of(self, now: datetime, owner: str, task: BackgroundTask) -> TaskView:
        running = task.is_running_at(now)
        if task.output_file is None:
            return TaskView(owner, task, running, False, None)
        written = self._probe.is_written(task.output_file)
        last_write = self._probe.last_write(task.output_file) or task.started_at
        return TaskView(owner, task, running, written, self._age(now, last_write))

    @staticmethod
    def _leftover(view: TaskView) -> list[Finding]:
        if not view.process_alive:
            return []
        task = view.task
        message = f"the agent is done, but {task.task_id} ({task.description}) still runs"
        return [Finding(Severity.WARNING, "LEFTOVER", view.owner, message)]

    def _task_findings(self, view: TaskView, owner_state: AgentState) -> list[Finding]:
        task = view.task
        if task.kind is not TaskKind.COMMAND or task.output_file is None or view.quiet_seconds is None:
            return []
        if view.running:
            return self._running_findings(view, owner_state)
        if (
            task.end is not None
            and task.end.outcome is TaskOutcome.COMPLETED
            and SUCCESS_SUMMARY in task.end.summary
        ):
            return self._suspicious_success(view)
        return []

    def _running_findings(self, view: TaskView, owner_state: AgentState) -> list[Finding]:
        task = view.task
        quiet = view.quiet_seconds or 0.0
        name = f"{task.task_id} ({task.description})"
        if not view.process_alive and quiet > self._thresholds.dead_grace:
            if owner_state is AgentState.WAITING:
                message = f"waits for {name}, but no process writes its output and no end notice came"
                return [Finding(Severity.ALERT, "WAITING-ON-DEAD", view.owner, message)]
            message = f"{name}: no process writes the output, no end notice"
            return [Finding(Severity.WARNING, "TASK-GONE", view.owner, message)]
        if view.process_alive and quiet > self._thresholds.quiet:
            message = f"{name}: no output for {self._minutes(quiet)}, the process is still alive"
            return [Finding(Severity.ALERT, "STALLED", view.owner, message)]
        error_line = self._error_line(view)
        if error_line:
            message = f"{name} still runs, its output has: {error_line}"
            return [Finding(Severity.WARNING, "ERROR-IN-OUTPUT", view.owner, message)]
        return []

    def _suspicious_success(self, view: TaskView) -> list[Finding]:
        error_line = self._error_line(view)
        if not error_line:
            return []
        task = view.task
        message = f"{task.task_id} ({task.description}) exited 0, but its output has: {error_line}"
        return [Finding(Severity.WARNING, "SUSPICIOUS-SUCCESS", view.owner, message)]

    def _error_line(self, view: TaskView) -> str:
        if view.task.output_file is None:
            return ""
        for line in reversed(self._probe.tail(view.task.output_file)):
            if self._thresholds.error_pattern.search(line):
                flat = " ".join(line.split())
                return flat if len(flat) <= LINE_WIDTH else flat[: LINE_WIDTH - 1] + "…"
        return ""

    @staticmethod
    def _age(now: datetime, then: datetime) -> float:
        return max(0.0, (now - then).total_seconds())

    @staticmethod
    def _minutes(seconds: float) -> str:
        return f"{int(seconds // SECONDS_PER_MINUTE)} min"
