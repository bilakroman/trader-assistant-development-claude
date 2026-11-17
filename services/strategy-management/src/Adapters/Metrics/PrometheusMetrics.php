<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Metrics;

use Prometheus\CollectorRegistry;
use Prometheus\RenderTextFormat;
use StrategyManagement\Application\RunMetrics;
use StrategyManagement\Domain\RunState;

/** Prometheus metrics of the service: runtime defaults, HTTP requests and the run life cycle. */
final readonly class PrometheusMetrics implements RunMetrics
{
    public const CONTENT_TYPE = RenderTextFormat::MIME_TYPE;
    private const DURATION_BUCKETS = [0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0];
    private const REQUEST_LABELS = ['method', 'route', 'status'];

    public function __construct(private CollectorRegistry $registry, private RuntimeMetrics $runtime)
    {
    }

    /** Makes the worker's counters visible with value 0 before the first change happens. */
    public function announceWorker(): void
    {
        $this->registry->getOrRegisterGauge('', 'outbox_pending_messages', 'Outgoing messages committed but not yet confirmed by their broker.')->set(0);
    }

    public function runStarted(): void
    {
        $this->registry->getOrRegisterCounter('', 'runs_started_total', 'Runs created by a start request.')->inc();
    }

    public function stateChanged(RunState $state): void
    {
        $this->registry->getOrRegisterCounter('', 'run_state_changes_total', 'State changes of runs, by the state entered.', ['state'])->inc([$state->value]);
    }

    public function outboxPending(int $messages): void
    {
        $this->registry->getOrRegisterGauge('', 'outbox_pending_messages', 'Outgoing messages committed but not yet confirmed by their broker.')->set($messages);
    }

    public function observeRequest(string $method, string $route, int $status, float $seconds): void
    {
        $labels = [$method, $route, (string) $status];
        $this->registry->getOrRegisterCounter('', 'http_requests_total', 'HTTP requests handled.', self::REQUEST_LABELS)->inc($labels);
        $this->registry->getOrRegisterHistogram('', 'http_request_duration_seconds', 'Duration of HTTP requests.', self::REQUEST_LABELS, self::DURATION_BUCKETS)
            ->observe($seconds, $labels);
    }

    public function render(): string
    {
        $this->runtime->publishTo($this->registry);

        return (new RenderTextFormat())->render($this->registry->getMetricFamilySamples());
    }
}
