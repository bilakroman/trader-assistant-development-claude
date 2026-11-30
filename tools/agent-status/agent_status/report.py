"""Renderers: the full text report and the one-line summary for a status line."""

from __future__ import annotations

from collections import Counter

from agent_status.model import AgentState, Severity, StatusReport, TaskView

SECONDS_PER_MINUTE = 60
SECONDS_PER_HOUR = 3600
NOTHING = "  (none)"


class DurationFormatter:
    """Short human durations: 45s, 12m, 3h05m."""

    def format(self, seconds: float | None) -> str:
        """Return the duration, or '-' when unknown."""
        if seconds is None:
            return "-"
        whole = int(seconds)
        if whole < SECONDS_PER_MINUTE:
            return f"{whole}s"
        if whole < SECONDS_PER_HOUR:
            return f"{whole // SECONDS_PER_MINUTE}m"
        return f"{whole // SECONDS_PER_HOUR}h{(whole % SECONDS_PER_HOUR) // SECONDS_PER_MINUTE:02d}m"


class TextRenderer:
    """The full report: findings first, then agents, background tasks and plans."""

    def __init__(self, durations: DurationFormatter) -> None:
        """Take the duration formatter."""
        self._durations = durations

    def render(self, report: StatusReport) -> str:
        """Return the report as text."""
        lines = [f"agent-status  {report.generated_at.astimezone():%Y-%m-%d %H:%M:%S}", "", "FINDINGS"]
        lines += [
            f"  {item.severity.value:<5} {item.code:<18} {item.agent_label.strip()}: {item.message}"
            for item in report.findings
        ] or ["  none"]
        lines += ["", "AGENTS  (state, time since last event, last action)"]
        lines += [
            f"  {agent.state.value:<9} {self._durations.format(agent.age_seconds):>6}  "
            f"{agent.label:<44.44} {agent.last_action}"
            for agent in report.agents
        ] or [NOTHING]
        lines += ["", "BACKGROUND TASKS  (state, quiet for, owner, task, output file)"]
        lines += [self._task_line(task) for task in report.tasks] or [NOTHING]
        lines += ["", "PLANS  (done/total, first open step)"]
        lines += [
            f"  {plan.name:<16} {plan.done:>2}/{plan.total:<2} {plan.current_step}" for plan in report.plans
        ] or [NOTHING]
        return "\n".join(lines) + "\n"

    def _task_line(self, view: TaskView) -> str:
        task = view.task
        line = (
            f"  {self._state(view):<9} {self._durations.format(view.quiet_seconds):>6}  "
            f"{view.owner.strip():<30.30} {task.task_id} {task.description}"
        )
        if view.running and task.output_file is not None:
            line += f"\n{'':<19}{task.output_file}"
        return line

    @staticmethod
    def _state(view: TaskView) -> str:
        task = view.task
        if task.end is not None:
            return task.end.outcome.value
        if not view.running:
            return "expired"
        if task.output_file is None or view.process_alive:
            return "running"
        return "no-proc"


class LineRenderer:
    """One line for a terminal title or the Claude Code status line."""

    def render(self, report: StatusReport) -> str:
        """Return e.g. 'agents: 1 working, 2 waiting | tasks: 3 running | ALERT 1 STALLED'."""
        states = Counter(agent.state for agent in report.agents if agent.state is not AgentState.FINISHED)
        agents = ", ".join(f"{count} {state.value}" for state, count in states.items()) or "none active"
        running = sum(1 for task in report.tasks if task.running)
        codes = Counter(finding.code for finding in report.findings if finding.severity is Severity.ALERT)
        alerts = " ".join(f"{count} {code}" for code, count in codes.items())
        return f"agents: {agents} | tasks: {running} running" + (f" | ALERT {alerts}" if alerts else "")
