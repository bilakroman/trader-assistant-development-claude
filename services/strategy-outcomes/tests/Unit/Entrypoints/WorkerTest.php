<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Unit\Entrypoints;

use DateTimeImmutable;
use PHPUnit\Framework\TestCase;
use Prometheus\CollectorRegistry;
use Prometheus\Storage\InMemory;
use StrategyOutcomes\Adapters\Metrics\PrometheusMetrics;
use StrategyOutcomes\Adapters\Metrics\RuntimeMetrics;
use StrategyOutcomes\Entrypoints\OperationalEndpoints;
use StrategyOutcomes\Entrypoints\Worker\ProcessShutdownSignal;
use StrategyOutcomes\Entrypoints\Worker\ServingPauser;
use StrategyOutcomes\Entrypoints\Worker\WorkerHeartbeat;
use StrategyOutcomes\Entrypoints\Worker\WorkerHttpServer;
use StrategyOutcomes\Tests\Support\FixedClock;
use StrategyOutcomes\Tests\Support\LagStream;
use StrategyOutcomes\Tests\Support\RecordingLogger;
use StrategyOutcomes\Tests\Support\RecordingMetrics;
use StrategyOutcomes\Tests\Support\StubReadiness;

final class WorkerTest extends TestCase
{
    private PrometheusMetrics $metrics;
    private WorkerHttpServer $server;

    protected function setUp(): void
    {
        $this->metrics = new PrometheusMetrics(new CollectorRegistry(new InMemory(), false), new RuntimeMetrics());
        $endpoints = new OperationalEndpoints([new StubReadiness('database', true), new StubReadiness('kafka', false)], $this->metrics);
        $this->server = new WorkerHttpServer('tcp://127.0.0.1:0', $endpoints, $this->metrics, new FixedClock(), new RecordingLogger());
        $this->server->listen();
    }

    protected function tearDown(): void
    {
        $this->server->close();
    }

    public function testLivenessIsAnsweredOverHttp(): void
    {
        $response = $this->request('GET /health/live HTTP/1.1');

        self::assertStringStartsWith('HTTP/1.1 200 OK', $response);
        self::assertStringEndsWith('{"status":"ok"}', $response);
    }

    public function testReadinessReportsTheFailingCheckWith503(): void
    {
        $response = $this->request('GET /health/ready HTTP/1.1');

        self::assertStringStartsWith('HTTP/1.1 503 Service Unavailable', $response);
        self::assertStringContainsString('"kafka":"unavailable"', $response);
        self::assertStringContainsString('"database":"ok"', $response);
    }

    public function testMetricsAreServedAndCountTheWorkersOwnRequests(): void
    {
        $this->request('GET /health/live HTTP/1.1');

        $response = $this->request('GET /metrics?x=1 HTTP/1.1');

        self::assertStringStartsWith('HTTP/1.1 200 OK', $response);
        self::assertStringContainsString('http_requests_total{method="GET",route="/health/live",status="200"} 1', $response);
    }

    public function testUnknownPathsAndOtherMethodsAreNotFound(): void
    {
        self::assertStringStartsWith('HTTP/1.1 404 Not Found', $this->request('GET /nothing HTTP/1.1'));
        self::assertStringStartsWith('HTTP/1.1 404 Not Found', $this->request('POST /metrics HTTP/1.1'));
    }

    public function testServingWithoutAWaitingConnectionReturnsWhenTheWaitEnds(): void
    {
        $this->server->serve(0.0);

        $this->addToAssertionCount(1);
    }

    public function testThePauserReturnsImmediatelyWhenShutdownWasRequested(): void
    {
        $shutdown = new ProcessShutdownSignal();
        $shutdown->request();

        (new ServingPauser($this->server, new FixedClock(), $shutdown))->pause(30.0);

        $this->addToAssertionCount(1);
    }

    public function testThePauserServesRequestsWhileItWaits(): void
    {
        $shutdown = new ProcessShutdownSignal();
        $connection = $this->open('GET /health/live HTTP/1.1');
        $pauser = new ServingPauser($this->server, $this->advancingClock(), $shutdown);

        $pauser->pause(0.5);

        self::assertStringStartsWith('HTTP/1.1 200 OK', (string) stream_get_contents($connection));
    }

    public function testTheHeartbeatServesRequestsAndReadsTheLagOncePerInterval(): void
    {
        $clock = new FixedClock();
        $metrics = new RecordingMetrics();
        $stream = new LagStream(42);
        $heartbeat = new WorkerHeartbeat($this->server, $stream, $metrics, $clock);
        $connection = $this->open('GET /health/live HTTP/1.1');

        $heartbeat->beat();
        $heartbeat->beat();
        $clock->advanceSeconds(11);
        $heartbeat->beat();

        self::assertSame(42, $metrics->lag);
        self::assertSame(2, $stream->lagReads);
        self::assertStringStartsWith('HTTP/1.1 200 OK', (string) stream_get_contents($connection));
    }

    public function testShutdownSignalIsSetOnRequest(): void
    {
        $signal = new ProcessShutdownSignal();

        self::assertFalse($signal->isRequested());
        $signal->request();
        self::assertTrue($signal->isRequested());
    }

    private function request(string $requestLine): string
    {
        $connection = $this->open($requestLine);
        $this->server->serve(1.0);

        return (string) stream_get_contents($connection);
    }

    /** @return resource */
    private function open(string $requestLine)
    {
        $connection = stream_socket_client('tcp://'.$this->server->boundAddress(), $code, $message, 2.0);
        self::assertIsResource($connection, (string) $message);
        fwrite($connection, $requestLine."\r\nHost: test\r\n\r\n");

        return $connection;
    }

    private function advancingClock(): FixedClock
    {
        return new class extends FixedClock {
            private int $calls = 0;

            public function now(): DateTimeImmutable
            {
                return parent::now()->modify(sprintf('+%d milliseconds', 300 * $this->calls++));
            }
        };
    }
}
