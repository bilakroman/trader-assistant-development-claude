<?php

declare(strict_types=1);

namespace StrategyOutcomes\Adapters\Metrics;

use Prometheus\CollectorRegistry;
use Prometheus\RenderTextFormat;
use StrategyOutcomes\Application\ConsumerMetrics;

/** Prometheus metrics of the service: runtime defaults, HTTP requests and the consumer counters. */
final readonly class PrometheusMetrics implements ConsumerMetrics
{
    public const CONTENT_TYPE = RenderTextFormat::MIME_TYPE;
    private const DURATION_BUCKETS = [0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0];
    private const REQUEST_LABELS = ['method', 'route', 'status'];

    public function __construct(private CollectorRegistry $registry, private RuntimeMetrics $runtime)
    {
    }

    /** Makes the consumer counters visible with value 0 before the first event arrives. */
    public function announceConsumer(): void
    {
        $this->registry->getOrRegisterCounter('', 'events_stored_total', 'Strategy events stored.')->incBy(0);
        $this->registry->getOrRegisterCounter('', 'events_duplicate_total', 'Strategy events received again and ignored.')->incBy(0);
        $this->registry->getOrRegisterGauge('', 'consumer_lag_messages', 'Messages published but not yet committed by the consumer group.')->set(0);
    }

    public function eventStored(): void
    {
        $this->registry->getOrRegisterCounter('', 'events_stored_total', 'Strategy events stored.')->inc();
    }

    public function eventDuplicate(): void
    {
        $this->registry->getOrRegisterCounter('', 'events_duplicate_total', 'Strategy events received again and ignored.')->inc();
    }

    public function consumerLag(int $messages): void
    {
        $this->registry->getOrRegisterGauge('', 'consumer_lag_messages', 'Messages published but not yet committed by the consumer group.')->set($messages);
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
