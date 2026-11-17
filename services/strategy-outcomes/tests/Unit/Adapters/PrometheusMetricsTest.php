<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Unit\Adapters;

use PHPUnit\Framework\TestCase;
use Prometheus\CollectorRegistry;
use Prometheus\Storage\InMemory;
use StrategyOutcomes\Adapters\Metrics\PrometheusMetrics;
use StrategyOutcomes\Adapters\Metrics\RuntimeMetrics;

final class PrometheusMetricsTest extends TestCase
{
    private PrometheusMetrics $metrics;

    protected function setUp(): void
    {
        $this->metrics = new PrometheusMetrics(new CollectorRegistry(new InMemory(), false), new RuntimeMetrics());
    }

    public function testConsumerCountersAndLagAreExposed(): void
    {
        $this->metrics->announceConsumer();
        $this->metrics->eventStored();
        $this->metrics->eventStored();
        $this->metrics->eventDuplicate();
        $this->metrics->consumerLag(17);

        $text = $this->metrics->render();

        self::assertStringContainsString("events_stored_total 2\n", $text);
        self::assertStringContainsString("events_duplicate_total 1\n", $text);
        self::assertStringContainsString("consumer_lag_messages 17\n", $text);
    }

    public function testCountersStartAtZeroWhenAnnounced(): void
    {
        $this->metrics->announceConsumer();

        self::assertStringContainsString("events_stored_total 0\n", $this->metrics->render());
    }

    public function testHttpRequestsAreCountedAndTimedPerMethodRouteAndStatus(): void
    {
        $this->metrics->observeRequest('GET', '/api/v1/runs/{run_id}/events', 200, 0.02);
        $this->metrics->observeRequest('GET', '/api/v1/runs/{run_id}/events', 400, 0.001);

        $text = $this->metrics->render();

        self::assertStringContainsString('http_requests_total{method="GET",route="/api/v1/runs/{run_id}/events",status="200"} 1', $text);
        self::assertStringContainsString('http_requests_total{method="GET",route="/api/v1/runs/{run_id}/events",status="400"} 1', $text);
        self::assertStringContainsString('http_request_duration_seconds_count{method="GET",route="/api/v1/runs/{run_id}/events",status="200"} 1', $text);
    }

    public function testRuntimeDefaultMetricsAreExposed(): void
    {
        $text = $this->metrics->render();

        self::assertStringContainsString('php_memory_usage_bytes ', $text);
        self::assertStringContainsString('process_resident_memory_bytes ', $text);
        self::assertStringContainsString('php_info{version="'.PHP_VERSION.'"} 1', $text);
    }

    public function testLabelsNeverCarryIdentifiers(): void
    {
        $this->metrics->observeRequest('GET', '/api/v1/runs/{run_id}/events', 200, 0.01);

        self::assertDoesNotMatchRegularExpression('/[0-9a-f]{8}-[0-9a-f]{4}-/', $this->metrics->render());
    }
}
