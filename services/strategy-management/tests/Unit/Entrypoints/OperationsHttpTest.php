<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Entrypoints;

use PHPUnit\Framework\TestCase;
use StrategyManagement\Tests\Support\ContractSchemas;
use StrategyManagement\Tests\Support\HttpHarness;
use StrategyManagement\Tests\Support\StubReadiness;

final class OperationsHttpTest extends TestCase
{
    public function testLivenessAnswersOk(): void
    {
        $response = (new HttpHarness())->get('/health/live');

        self::assertSame(200, $response->getStatusCode());
        self::assertSame('{"status":"ok"}', $response->getContent());
    }

    public function testHealthAndMetricsRequestsAreLoggedAtDebugLevelOnly(): void
    {
        $http = new HttpHarness();

        $http->get('/health/live');
        $http->get('/health/ready');
        $http->get('/metrics');

        self::assertSame([], $http->logger->recordsAt('info'));
        self::assertCount(3, $http->logger->recordsAt('debug'));
    }

    public function testReadinessAnswersOkWhenEveryCheckIsReady(): void
    {
        $http = new HttpHarness([new StubReadiness('database', true)]);

        $response = $http->get('/health/ready');
        $body = json_decode((string) $response->getContent());

        self::assertSame(200, $response->getStatusCode());
        self::assertSame([], (new ContractSchemas())->errorsAgainstOpenApi('Health', $body));
        self::assertSame('ok', $body->checks->database);
    }

    public function testReadinessAnswers503WhenACheckFails(): void
    {
        $http = new HttpHarness([new StubReadiness('database', false)]);

        $response = $http->get('/health/ready');
        $body = json_decode((string) $response->getContent());

        self::assertSame(503, $response->getStatusCode());
        self::assertSame('unavailable', $body->status);
        self::assertSame([], (new ContractSchemas())->errorsAgainstOpenApi('Health', $body));
    }

    public function testMetricsAreServedInTheTextExpositionFormat(): void
    {
        $http = new HttpHarness();
        $http->get('/health/live');

        $response = $http->get('/metrics');

        self::assertSame(200, $response->getStatusCode());
        self::assertStringStartsWith('text/plain', (string) $response->headers->get('Content-Type'));
        self::assertStringContainsString('http_requests_total{method="GET",route="/health/live",status="200"} 1', (string) $response->getContent());
    }
}
