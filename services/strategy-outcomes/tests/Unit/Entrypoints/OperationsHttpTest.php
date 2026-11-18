<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Unit\Entrypoints;

use PHPUnit\Framework\TestCase;
use StrategyOutcomes\Tests\Support\ContractSchemas;
use StrategyOutcomes\Tests\Support\HttpHarness;
use StrategyOutcomes\Tests\Support\InMemoryEventRepository;
use StrategyOutcomes\Tests\Support\StubReadiness;

final class OperationsHttpTest extends TestCase
{
    public function testHealthAndMetricsRequestsAreLoggedAtDebugLevelOnly(): void
    {
        $http = new HttpHarness(new InMemoryEventRepository());

        $http->get('/health/live');
        $http->get('/health/ready');
        $http->get('/metrics');

        self::assertSame([], $http->logger->recordsAt('info'));
        self::assertCount(3, $http->logger->recordsAt('debug'));
    }

    public function testLivenessAnswersOk(): void
    {
        $response = (new HttpHarness(new InMemoryEventRepository()))->get('/health/live');

        self::assertSame(200, $response->getStatusCode());
        self::assertSame('{"status":"ok"}', $response->getContent());
    }

    public function testReadinessAnswersOkWhenEveryCheckIsReady(): void
    {
        $http = new HttpHarness(new InMemoryEventRepository(), [new StubReadiness('database', true)]);

        $response = $http->get('/health/ready');
        $body = json_decode((string) $response->getContent());

        self::assertSame(200, $response->getStatusCode());
        self::assertSame([], (new ContractSchemas())->errorsAgainstOpenApi('Health', $body));
        self::assertSame('ok', $body->checks->database);
    }

    public function testReadinessAnswers503WhenACheckFails(): void
    {
        $http = new HttpHarness(new InMemoryEventRepository(), [new StubReadiness('database', false)]);

        $response = $http->get('/health/ready');
        $body = json_decode((string) $response->getContent());

        self::assertSame(503, $response->getStatusCode());
        self::assertSame('unavailable', $body->status);
        self::assertSame([], (new ContractSchemas())->errorsAgainstOpenApi('Health', $body));
    }

    public function testMetricsAreServedInTheTextExpositionFormat(): void
    {
        $http = new HttpHarness(new InMemoryEventRepository());
        $http->get('/health/live');

        $response = $http->get('/metrics');

        self::assertSame(200, $response->getStatusCode());
        self::assertStringStartsWith('text/plain', (string) $response->headers->get('Content-Type'));
        self::assertStringContainsString('http_requests_total{method="GET",route="/health/live",status="200"} 1', (string) $response->getContent());
    }
}
