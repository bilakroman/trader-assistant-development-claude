<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Unit\Entrypoints;

use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;
use stdClass;
use StrategyOutcomes\Tests\Support\ContractSchemas;
use StrategyOutcomes\Tests\Support\EventFactory;
use StrategyOutcomes\Tests\Support\FixedClock;
use StrategyOutcomes\Tests\Support\HttpHarness;
use StrategyOutcomes\Tests\Support\InMemoryEventRepository;

final class RunEventsHttpTest extends TestCase
{
    private const ENDPOINT = '/api/v1/runs/'.EventFactory::RUN_ID.'/events';

    private ContractSchemas $contracts;
    private InMemoryEventRepository $repository;
    private HttpHarness $http;

    protected function setUp(): void
    {
        $this->contracts = new ContractSchemas();
        $this->repository = new InMemoryEventRepository();
        $this->http = new HttpHarness($this->repository);
    }

    public function testAPageOfEventsValidatesAgainstTheContract(): void
    {
        $this->storeEvents(3);

        $response = $this->http->get(self::ENDPOINT);
        $body = json_decode((string) $response->getContent());

        self::assertSame(200, $response->getStatusCode());
        self::assertStringStartsWith('application/json', (string) $response->headers->get('Content-Type'));
        self::assertSame([], $this->contracts->errorsAgainstOpenApi('EventPage', $body));
        foreach ($body->items as $item) {
            self::assertSame([], $this->contracts->errorsAgainstSchemaFile('strategy-event.schema.json', $item));
        }
        self::assertSame([1, 2, 3], array_map(static fn (stdClass $item): int => $item->sequence, $body->items));
        self::assertNull($body->next_after_sequence);
    }

    public function testAServedRequestIsLoggedAtInfoLevelWithPathTemplateStatusAndDuration(): void
    {
        $this->http->get(self::ENDPOINT.'?limit=5');

        $info = $this->http->logger->recordsAt('info');
        self::assertCount(1, $info);
        self::assertSame('request served', $info[0]['message']);
        self::assertSame(['method', 'path_template', 'status', 'duration_seconds'], array_keys($info[0]['context']));
        self::assertSame('/api/v1/runs/{run_id}/events', $info[0]['context']['path_template']);
        self::assertSame(200, $info[0]['context']['status']);
    }

    public function testPagesAreServedInOrderAcrossTheCursor(): void
    {
        $this->storeEvents(50);
        $sequences = [];
        $cursor = 0;

        do {
            $body = json_decode((string) $this->http->get(self::ENDPOINT.'?limit=20&after_sequence='.$cursor)->getContent());
            self::assertSame([], $this->contracts->errorsAgainstOpenApi('EventPage', $body));
            array_push($sequences, ...array_map(static fn (stdClass $item): int => $item->sequence, $body->items));
            $cursor = $body->next_after_sequence;
        } while (null !== $cursor);

        self::assertSame(range(1, 50), $sequences);
    }

    public function testRunWithoutEventsYieldsAnEmptyPage(): void
    {
        $response = $this->http->get('/api/v1/runs/0b3d4c5e-1111-4222-8333-444455556666/events');

        self::assertSame(200, $response->getStatusCode());
        self::assertSame('{"items":[],"next_after_sequence":null}', $response->getContent());
    }

    public function testDetailsAreServedAsStoredIncludingUnknownFields(): void
    {
        $json = '{"instrument":"EURUSD","price":"1.08371","strategy_note":{"score":0.5,"tags":["a","b"],"empty":{}}}';
        $this->repository->store(EventFactory::event(1, EventFactory::RUN_ID, $json), (new FixedClock())->now());

        $body = (string) $this->http->get(self::ENDPOINT)->getContent();

        self::assertStringContainsString('"details":'.$json, $body);
    }

    public function testEventWithoutDetailsHasNoDetailsKey(): void
    {
        $this->repository->store(EventFactory::event(1, EventFactory::RUN_ID, null), (new FixedClock())->now());

        $item = json_decode((string) $this->http->get(self::ENDPOINT)->getContent())->items[0];

        self::assertObjectNotHasProperty('details', $item);
        self::assertSame([], $this->contracts->errorsAgainstSchemaFile('strategy-event.schema.json', $item));
    }

    #[DataProvider('invalidQueries')]
    public function testInvalidParametersYieldAValidationProblem(string $uri): void
    {
        $response = $this->http->get($uri);
        $problem = json_decode((string) $response->getContent());

        self::assertSame(400, $response->getStatusCode());
        self::assertSame('application/problem+json', $response->headers->get('Content-Type'));
        self::assertSame('VALIDATION_FAILED', $problem->code);
        self::assertFalse($problem->retryable);
        self::assertSame([], $this->contracts->errorsAgainstSchemaFile('error.schema.json', $problem));
        self::assertSame([], $this->contracts->errorsAgainstOpenApi('Problem', $problem));
    }

    /** @return iterable<string, array{string}> */
    public static function invalidQueries(): iterable
    {
        yield 'run id not a uuid' => ['/api/v1/runs/not-a-uuid/events'];
        yield 'negative cursor' => [self::ENDPOINT.'?after_sequence=-1'];
        yield 'limit zero' => [self::ENDPOINT.'?limit=0'];
        yield 'limit too large' => [self::ENDPOINT.'?limit=1001'];
        yield 'limit not a number' => [self::ENDPOINT.'?limit=many'];
        yield 'limit given as list' => [self::ENDPOINT.'?limit[]=5'];
    }

    public function testStoreOutageYieldsARetryableInternalError(): void
    {
        $this->repository->failReads();

        $response = $this->http->get(self::ENDPOINT);
        $problem = json_decode((string) $response->getContent());

        self::assertSame(500, $response->getStatusCode());
        self::assertSame('INTERNAL_ERROR', $problem->code);
        self::assertTrue($problem->retryable);
        self::assertSame([], $this->contracts->errorsAgainstSchemaFile('error.schema.json', $problem));
    }

    public function testUnknownPathYieldsANotFoundProblem(): void
    {
        $response = $this->http->get('/api/v1/nothing');
        $problem = json_decode((string) $response->getContent());

        self::assertSame(404, $response->getStatusCode());
        self::assertSame('NOT_FOUND', $problem->code);
        self::assertSame([], $this->contracts->errorsAgainstSchemaFile('error.schema.json', $problem));
    }

    public function testOtherMethodsAreNotServed(): void
    {
        self::assertSame(404, $this->http->post(self::ENDPOINT)->getStatusCode());
    }

    public function testTheCorrelationIdOfTheCallerIsEchoedAndAlsoInProblems(): void
    {
        $id = 'f8d9b6c7-2ade-4e3f-8b5c-6d7e8f9a0b12';

        $ok = $this->http->get(self::ENDPOINT, ['X-Correlation-Id' => $id]);
        $problem = $this->http->get(self::ENDPOINT.'?limit=0', ['X-Correlation-Id' => $id]);

        self::assertSame($id, $ok->headers->get('X-Correlation-Id'));
        self::assertSame($id, json_decode((string) $problem->getContent())->correlation_id);
    }

    public function testACorrelationIdIsGeneratedWhenMissingOrInvalid(): void
    {
        $missing = $this->http->get(self::ENDPOINT)->headers->get('X-Correlation-Id');
        $invalid = $this->http->get(self::ENDPOINT, ['X-Correlation-Id' => 'not-a-uuid'])->headers->get('X-Correlation-Id');

        self::assertMatchesRegularExpression('/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/', (string) $missing);
        self::assertMatchesRegularExpression('/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/', (string) $invalid);
        self::assertNotSame($missing, $invalid);
    }

    public function testRequestsAreCountedByTheRouteTemplateNotTheUrl(): void
    {
        $this->http->get(self::ENDPOINT);
        $this->http->get('/api/v1/nothing');

        $text = $this->http->metrics->render();

        self::assertStringContainsString('http_requests_total{method="GET",route="/api/v1/runs/{run_id}/events",status="200"} 1', $text);
        self::assertStringContainsString('http_requests_total{method="GET",route="unmatched",status="404"} 1', $text);
    }

    private function storeEvents(int $count): void
    {
        for ($sequence = 1; $sequence <= $count; ++$sequence) {
            $this->repository->store(EventFactory::event($sequence), (new FixedClock())->now());
        }
    }
}
