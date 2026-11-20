<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Entrypoints;

use PHPUnit\Framework\TestCase;
use Prometheus\CollectorRegistry;
use Prometheus\Storage\InMemory;
use StrategyManagement\Adapters\Metrics\PrometheusMetrics;
use StrategyManagement\Adapters\Metrics\RuntimeMetrics;
use StrategyManagement\Entrypoints\OperationalEndpoints;
use StrategyManagement\Entrypoints\Worker\ProcessShutdownSignal;
use StrategyManagement\Entrypoints\Worker\WorkerHttpServer;
use StrategyManagement\Tests\Support\FixedClock;
use StrategyManagement\Tests\Support\RecordingLogger;
use StrategyManagement\Tests\Support\StubReadiness;

final class WorkerServerTest extends TestCase
{
    private PrometheusMetrics $metrics;
    private WorkerHttpServer $server;

    protected function setUp(): void
    {
        $this->metrics = new PrometheusMetrics(new CollectorRegistry(new InMemory(), false), new RuntimeMetrics());
        $endpoints = new OperationalEndpoints([new StubReadiness('database', true), new StubReadiness('rabbitmq', false)], $this->metrics);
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
        self::assertStringContainsString('"rabbitmq":"unavailable"', $response);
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
}
