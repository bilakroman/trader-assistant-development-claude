<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Entrypoints;

use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;
use stdClass;
use StrategyManagement\Domain\Run;
use StrategyManagement\Domain\RunId;
use StrategyManagement\Domain\StateReason;
use StrategyManagement\Tests\Support\ContractSchemas;
use StrategyManagement\Tests\Support\HttpHarness;
use Symfony\Component\HttpFoundation\Response;

/** The REST API as strategy-management.openapi.yaml defines it; every body is validated against the contract. */
final class RunsHttpTest extends TestCase
{
    private ContractSchemas $contracts;
    private HttpHarness $http;

    protected function setUp(): void
    {
        $this->contracts = new ContractSchemas();
        $this->http = new HttpHarness();
    }

    public function testStartAnswers202WithAStartingRunOnTheStrategysTimeframe(): void
    {
        $response = $this->http->post('/api/v1/runs', '{"instrument":"EURUSD"}');
        $body = $this->json($response->getContent());

        self::assertSame(202, $response->getStatusCode());
        self::assertSame([], $this->contracts->errorsAgainstOpenApi('Run', $body));
        self::assertSame([], $this->contracts->errorsAgainstSchemaFile('run.schema.json', $body));
        self::assertSame('starting', $body->state);
        self::assertSame('M5', $body->timeframe);
        self::assertSame('live', $body->mode);
        self::assertSame('every-fifth-candle', $body->strategy_id);
        self::assertSame(1, $body->state_version);
    }

    public function testAServedRequestIsLoggedAtInfoLevelWithRouteTemplateStatusAndDuration(): void
    {
        $this->http->post('/api/v1/runs', '{"instrument":"EURUSD"}');

        $served = array_values(array_filter(
            $this->http->logger->recordsAt('info'),
            static fn (array $record): bool => 'request served' === $record['message'],
        ));
        self::assertCount(1, $served);
        self::assertSame(['method', 'path_template', 'status', 'duration_seconds'], array_keys($served[0]['context']));
        self::assertSame('POST', $served[0]['context']['method']);
        self::assertSame('/api/v1/runs', $served[0]['context']['path_template']);
        self::assertSame(202, $served[0]['context']['status']);
    }

    public function testASecondStartIsAConflictProblem(): void
    {
        $this->http->post('/api/v1/runs', '{"instrument":"EURUSD"}');

        $response = $this->http->post('/api/v1/runs', '{"instrument":"EURUSD"}');

        $this->assertProblem($response, 409, 'CONFLICT', false);
    }

    public function testAnInstrumentThatIsNotServedIsNotFound(): void
    {
        $response = $this->http->post('/api/v1/runs', '{"instrument":"GBPUSD"}');

        $this->assertProblem($response, 404, 'NOT_FOUND', false);
    }

    #[DataProvider('invalidStartBodies')]
    public function testAnInvalidStartBodyIsAValidationProblem(string $body): void
    {
        $response = $this->http->post('/api/v1/runs', $body);

        $this->assertProblem($response, 400, 'VALIDATION_FAILED', false);
        self::assertSame([], $this->http->database->runs);
    }

    /** @return iterable<string, array{string}> */
    public static function invalidStartBodies(): iterable
    {
        yield 'empty body' => [''];
        yield 'not json' => ['{"instrument":'];
        yield 'a list' => ['["EURUSD"]'];
        yield 'empty object' => ['{}'];
        yield 'instrument not text' => ['{"instrument":5}'];
        yield 'malformed instrument' => ['{"instrument":"eur/usd"}'];
        yield 'extra field' => ['{"instrument":"EURUSD","timeframe":"M1"}'];
    }

    public function testLatestIsNullBeforeAnyRun(): void
    {
        $response = $this->http->get('/api/v1/runs/latest');
        $body = $this->json($response->getContent());

        self::assertSame(200, $response->getStatusCode());
        self::assertSame([], $this->contracts->errorsAgainstOpenApi('LatestRun', $body));
        self::assertNull($body->run);
    }

    public function testLatestReturnsTheRunThatWasJustStarted(): void
    {
        $started = $this->json($this->http->post('/api/v1/runs', '{"instrument":"EURUSD"}')->getContent());

        $response = $this->http->get('/api/v1/runs/latest');
        $body = $this->json($response->getContent());

        self::assertSame(200, $response->getStatusCode());
        self::assertSame([], $this->contracts->errorsAgainstOpenApi('LatestRun', $body));
        self::assertSame($started->run_id, $body->run->run_id);
        self::assertSame('starting', $body->run->state);
    }

    public function testGetReturnsTheRun(): void
    {
        $started = $this->json($this->http->post('/api/v1/runs', '{"instrument":"EURUSD"}')->getContent());

        $response = $this->http->get('/api/v1/runs/'.$started->run_id);

        self::assertSame(200, $response->getStatusCode());
        self::assertSame([], $this->contracts->errorsAgainstOpenApi('Run', $this->json($response->getContent())));
    }

    public function testGetOfAnUnknownRunIsNotFound(): void
    {
        $this->assertProblem($this->http->get('/api/v1/runs/6f1c2a9e-3b7d-4c55-9a51-2d0f8e4b7c11'), 404, 'NOT_FOUND', false);
    }

    public function testGetOfAMalformedIdIsAValidationProblem(): void
    {
        $this->assertProblem($this->http->get('/api/v1/runs/not-a-uuid'), 400, 'VALIDATION_FAILED', false);
    }

    public function testStopAnswers202WithAStoppingRun(): void
    {
        $started = $this->json($this->http->post('/api/v1/runs', '{"instrument":"EURUSD"}')->getContent());

        $response = $this->http->post('/api/v1/runs/'.$started->run_id.'/stop');
        $body = $this->json($response->getContent());

        self::assertSame(202, $response->getStatusCode());
        self::assertSame([], $this->contracts->errorsAgainstOpenApi('Run', $body));
        self::assertSame('stopping', $body->state);
        self::assertSame(2, $body->state_version);
    }

    public function testStopIsIdempotentAndAnsweredWith202(): void
    {
        $started = $this->json($this->http->post('/api/v1/runs', '{"instrument":"EURUSD"}')->getContent());
        $this->http->post('/api/v1/runs/'.$started->run_id.'/stop');

        $response = $this->http->post('/api/v1/runs/'.$started->run_id.'/stop');

        self::assertSame(202, $response->getStatusCode());
        self::assertSame('stopping', $this->json($response->getContent())->state);
    }

    public function testStopOfATerminalRunReturnsItUnchangedWith202(): void
    {
        $started = $this->json($this->http->post('/api/v1/runs', '{"instrument":"EURUSD"}')->getContent());
        $stored = $this->http->database->runs[$started->run_id];
        $run = Run::restore($stored);
        $run->markStopped(StateReason::ExecutorRestarted, $this->http->clock->now());
        $this->http->database->runs[$started->run_id] = $run->snapshot();

        $response = $this->http->post('/api/v1/runs/'.$started->run_id.'/stop');
        $body = $this->json($response->getContent());

        self::assertSame(202, $response->getStatusCode());
        self::assertSame('stopped', $body->state);
        self::assertSame('executor_restarted', $body->state_reason);
        self::assertSame([], $this->contracts->errorsAgainstOpenApi('Run', $body));
    }

    public function testStopOfAnUnknownRunIsNotFound(): void
    {
        $this->assertProblem($this->http->post('/api/v1/runs/'.RunId::fromString('6f1c2a9e-3b7d-4c55-9a51-2d0f8e4b7c11')->toString().'/stop'), 404, 'NOT_FOUND', false);
    }

    public function testStopOfAMalformedIdIsAValidationProblem(): void
    {
        $this->assertProblem($this->http->post('/api/v1/runs/x/stop'), 400, 'VALIDATION_FAILED', false);
    }

    public function testADatabaseOutageIsARetryableInternalError(): void
    {
        $this->http->database->unavailable = true;

        $this->assertProblem($this->http->get('/api/v1/runs/latest'), 500, 'INTERNAL_ERROR', true);
    }

    public function testTheCorrelationIdIsKeptWhenSuppliedAndGeneratedOtherwise(): void
    {
        $supplied = '0b9f1e8e-56a1-4d6c-8f0e-2c1a9f6d3e21';

        $kept = $this->http->get('/api/v1/runs/latest', ['X-Correlation-Id' => $supplied]);
        $generated = $this->http->get('/api/v1/runs/latest');
        $replaced = $this->http->get('/api/v1/runs/latest', ['X-Correlation-Id' => 'not a uuid']);

        self::assertSame($supplied, $kept->headers->get('X-Correlation-Id'));
        self::assertMatchesRegularExpression('/^[0-9a-f-]{36}$/', (string) $generated->headers->get('X-Correlation-Id'));
        self::assertNotSame('not a uuid', $replaced->headers->get('X-Correlation-Id'));
    }

    public function testProblemsCarryTheCorrelationIdOfTheRequest(): void
    {
        $supplied = '0b9f1e8e-56a1-4d6c-8f0e-2c1a9f6d3e21';

        $response = $this->http->get('/api/v1/runs/x', ['X-Correlation-Id' => $supplied]);

        self::assertSame($supplied, $this->json($response->getContent())->correlation_id);
    }

    public function testMetricsUseTheRouteTemplateNotTheRunId(): void
    {
        $started = $this->json($this->http->post('/api/v1/runs', '{"instrument":"EURUSD"}')->getContent());
        $this->http->get('/api/v1/runs/'.$started->run_id);

        $text = $this->http->metrics->render();

        self::assertStringContainsString('http_requests_total{method="GET",route="/api/v1/runs/{run_id}",status="200"} 1', $text);
        self::assertStringContainsString('runs_started_total 1', $text);
        self::assertStringContainsString('run_state_changes_total{state="starting"} 1', $text);
        self::assertStringNotContainsString($started->run_id, $text);
    }

    private function assertProblem(Response $response, int $status, string $code, bool $retryable): void
    {
        $body = $this->json($response->getContent());

        self::assertSame($status, $response->getStatusCode());
        self::assertStringStartsWith('application/problem+json', (string) $response->headers->get('Content-Type'));
        self::assertSame([], $this->contracts->errorsAgainstOpenApi('Problem', $body));
        self::assertSame([], $this->contracts->errorsAgainstSchemaFile('error.schema.json', $body));
        self::assertSame($code, $body->code);
        self::assertSame($status, $body->status);
        self::assertSame($retryable, $body->retryable);
    }

    private function json(string|false $content): stdClass
    {
        $decoded = json_decode((string) $content, false, 512, JSON_THROW_ON_ERROR);
        self::assertInstanceOf(stdClass::class, $decoded);

        return $decoded;
    }
}
