<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Adapters;

use PHPUnit\Framework\TestCase;
use Prometheus\CollectorRegistry;
use Prometheus\Storage\InMemory;
use StrategyManagement\Adapters\Metrics\PrometheusMetrics;
use StrategyManagement\Adapters\Metrics\RuntimeMetrics;
use StrategyManagement\Domain\RunState;

final class PrometheusMetricsTest extends TestCase
{
    private PrometheusMetrics $metrics;

    protected function setUp(): void
    {
        $this->metrics = new PrometheusMetrics(new CollectorRegistry(new InMemory(), false), new RuntimeMetrics());
    }

    public function testRunCountersAreExposed(): void
    {
        $this->metrics->runStarted();
        $this->metrics->stateChanged(RunState::Starting);
        $this->metrics->stateChanged(RunState::Running);
        $this->metrics->stateChanged(RunState::Running);

        $text = $this->metrics->render();

        self::assertStringContainsString("runs_started_total 1\n", $text);
        self::assertStringContainsString('run_state_changes_total{state="starting"} 1', $text);
        self::assertStringContainsString('run_state_changes_total{state="running"} 2', $text);
    }

    public function testTheOutboxGaugeIsVisibleBeforeTheFirstMessageAndFollowsTheCount(): void
    {
        $this->metrics->announceWorker();
        self::assertStringContainsString("outbox_pending_messages 0\n", $this->metrics->render());

        $this->metrics->outboxPending(7);

        self::assertStringContainsString("outbox_pending_messages 7\n", $this->metrics->render());
    }

    public function testHttpRequestsAreCountedAndTimedPerMethodRouteAndStatus(): void
    {
        $this->metrics->observeRequest('POST', '/api/v1/runs', 202, 0.02);
        $this->metrics->observeRequest('POST', '/api/v1/runs', 409, 0.001);

        $text = $this->metrics->render();

        self::assertStringContainsString('http_requests_total{method="POST",route="/api/v1/runs",status="202"} 1', $text);
        self::assertStringContainsString('http_requests_total{method="POST",route="/api/v1/runs",status="409"} 1', $text);
        self::assertStringContainsString('http_request_duration_seconds_count{method="POST",route="/api/v1/runs",status="202"} 1', $text);
    }

    public function testRuntimeDefaultMetricsAreExposed(): void
    {
        $text = $this->metrics->render();

        self::assertStringContainsString('php_memory_usage_bytes ', $text);
        self::assertStringContainsString('process_resident_memory_bytes ', $text);
        self::assertStringContainsString('php_info{version="'.PHP_VERSION.'"} 1', $text);
    }
}
