"""Prometheus metrics of the supervisor process (docs/design.md, strategy-execution)."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest
from prometheus_client.core import CounterMetricFamily
from prometheus_client.gc_collector import GCCollector
from prometheus_client.metrics_core import Metric
from prometheus_client.platform_collector import PlatformCollector
from prometheus_client.process_collector import ProcessCollector
from prometheus_client.registry import Collector

from application.candle_metrics import TimeframeRole
from application.command_metrics import CommandMetrics
from application.commands import CommandResult, CommandType
from application.http_metrics import HttpMetrics
from domain.timeframe import Timeframe
from domain.version_incident import VersionIncidentKind


class _EventsPublishedCollector(Collector):
    """Reports the events published by all run processes; the total lives in shared memory."""

    def __init__(self, total: Callable[[], int]) -> None:
        self._total = total

    def collect(self) -> Iterable[Metric]:
        family = CounterMetricFamily("strategy_events_published", "Strategy events published by runs.")
        family.add_metric([], float(self._total()))
        yield family


class _CandlesProcessedCollector(Collector):
    """Reports the candles processed by all run processes, by timeframe role."""

    def __init__(self, total: Callable[[TimeframeRole], int]) -> None:
        self._total = total

    def collect(self) -> Iterable[Metric]:
        family = CounterMetricFamily(
            "run_candles_processed", "Closed candles processed by runs.", labels=["timeframe_role"]
        )
        for role in TimeframeRole:
            family.add_metric([role.value], float(self._total(role)))
        yield family


class _VersionIncidentsCollector(Collector):
    """Reports the missed, late and recovered versions of all run processes, by timeframe."""

    _FAMILIES = {
        VersionIncidentKind.MISSED: (
            "market_structure_missed_versions",
            "Versions that did not arrive in time.",
        ),
        VersionIncidentKind.LATE: (
            "market_structure_late_versions",
            "Versions that arrived after they were missed.",
        ),
        VersionIncidentKind.RECOVERED: (
            "market_structure_recoveries",
            "Missed versions rebuilt from lower timeframes.",
        ),
    }

    def __init__(self, total: Callable[[VersionIncidentKind, Timeframe], int]) -> None:
        self._total = total

    def collect(self) -> Iterable[Metric]:
        for kind, (name, description) in self._FAMILIES.items():
            family = CounterMetricFamily(name, description, labels=["timeframe"])
            for timeframe in Timeframe:
                family.add_metric([timeframe.value], float(self._total(kind, timeframe)))
            yield family


class PrometheusMetrics(CommandMetrics, HttpMetrics):
    """Owns the registry; renders it for `/metrics`."""

    def __init__(
        self,
        live_runs: Callable[[], int],
        events_published: Callable[[], int],
        candles_processed: Callable[[TimeframeRole], int],
        version_incidents: Callable[[VersionIncidentKind, Timeframe], int],
    ) -> None:
        """Receive the functions that read the current values of the gauge and the cross-process counters."""
        self._registry = CollectorRegistry()
        ProcessCollector(registry=self._registry)
        PlatformCollector(registry=self._registry)
        GCCollector(registry=self._registry)
        self._registry.register(_EventsPublishedCollector(events_published))
        self._registry.register(_CandlesProcessedCollector(candles_processed))
        self._registry.register(_VersionIncidentsCollector(version_incidents))
        runs_active = Gauge(
            "runs_active", "Run processes that are starting or running.", registry=self._registry
        )
        runs_active.set_function(lambda: float(live_runs()))
        self._commands = Counter(
            "run_commands_total", "Commands handled.", ["type", "result"], registry=self._registry
        )
        self._requests = Counter(
            "http_requests_total",
            "HTTP requests served.",
            ["method", "route", "status"],
            registry=self._registry,
        )
        self._durations = Histogram(
            "http_request_duration_seconds",
            "HTTP request duration.",
            ["method", "route", "status"],
            registry=self._registry,
        )

    def command_handled(self, command_type: CommandType, result: CommandResult) -> None:
        """Count one command with its outcome."""
        self._commands.labels(command_type.value, result.value).inc()

    def request_served(self, method: str, route: str, status: int, duration_s: float) -> None:
        """Record one HTTP request."""
        labels = (method, route, str(status))
        self._requests.labels(*labels).inc()
        self._durations.labels(*labels).observe(duration_s)

    def render(self) -> bytes:
        """Render the registry in the Prometheus text format."""
        return generate_latest(self._registry)
