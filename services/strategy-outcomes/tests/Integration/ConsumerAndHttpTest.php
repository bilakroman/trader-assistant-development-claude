<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Integration;

use Doctrine\DBAL\Connection;
use PHPUnit\Framework\TestCase;
use Psr\Log\NullLogger;
use stdClass;
use StrategyOutcomes\Adapters\Kafka\KafkaSettings;
use StrategyOutcomes\Adapters\Kafka\RdKafkaEventStream;
use StrategyOutcomes\Adapters\Persistence\ConnectionFactory;
use StrategyOutcomes\Adapters\Persistence\DatabaseSettings;
use StrategyOutcomes\Adapters\Persistence\DbalEventRepository;
use StrategyOutcomes\Adapters\Persistence\MigrationFiles;
use StrategyOutcomes\Adapters\Persistence\MigrationRunner;
use StrategyOutcomes\Adapters\Time\SystemClock;
use StrategyOutcomes\Application\ConsumeStrategyEvents;
use StrategyOutcomes\Application\ListRunEvents;
use StrategyOutcomes\Application\ListRunEventsQuery;
use StrategyOutcomes\Application\RetryBackoff;
use StrategyOutcomes\Application\StoreEvent;
use StrategyOutcomes\Application\StrategyEventMessageParser;
use StrategyOutcomes\Domain\RunId;
use StrategyOutcomes\Domain\StrategyEvent;
use StrategyOutcomes\Entrypoints\Kernel;
use StrategyOutcomes\Tests\Support\ContractSchemas;
use StrategyOutcomes\Tests\Support\EventFactory;
use StrategyOutcomes\Tests\Support\EventProducer;
use StrategyOutcomes\Tests\Support\IntegrationEnvironment;
use StrategyOutcomes\Tests\Support\RecordingMetrics;
use StrategyOutcomes\Tests\Support\RecordingPauser;
use StrategyOutcomes\Tests\Support\StopWhen;
use StrategyOutcomes\Tests\Support\SwitchableShutdown;
use Symfony\Component\HttpFoundation\Request;

/**
 * The worker's consume loop against the compose Kafka and PostgreSQL with the real service accounts (so the ACLs
 * apply), and the real kernel answering HTTP over the stored data. Every run uses a fresh run id and its own consumer
 * group (prefix `strategy-outcomes`, which the account may use) so that it never meets the deployed worker's data.
 */
final class ConsumerAndHttpTest extends TestCase
{
    private const FIRST_BATCH = 50;
    private const SECOND_BATCH = 30;
    private const TIMEOUT_SECONDS = 120.0;

    private Connection $connection;
    private string $runId;
    private string $groupId;
    private EventProducer $producer;

    protected function setUp(): void
    {
        $this->groupId = 'strategy-outcomes-it-'.bin2hex(random_bytes(6));
        $this->connection = ConnectionFactory::create(DatabaseSettings::fromEnvironment(IntegrationEnvironment::forGroup($this->groupId)));
        (new MigrationRunner($this->connection, new MigrationFiles(dirname(__DIR__, 2).'/migrations')))->migrate();
        $hex = bin2hex(random_bytes(16));
        $this->runId = sprintf('%s-%s-4%s-8%s-%s', substr($hex, 0, 8), substr($hex, 8, 4), substr($hex, 13, 3), substr($hex, 17, 3), substr($hex, 20, 12));
        $this->producer = new EventProducer();
    }

    protected function tearDown(): void
    {
        $this->connection->executeStatement('DELETE FROM strategy_events WHERE run_id = :run_id', ['run_id' => $this->runId]);
    }

    public function testFiftyEventsPublishedTwiceAreStoredOnceAndServedInOrderAndACaughtUpRestartLosesNothing(): void
    {
        // The deployed worker may be consuming the same topic and storing first, so the split of one consumer's
        // outcomes into "stored" and "duplicate" is not asserted; the database and the number of deliveries are.
        $this->publishShuffledTwice(1, self::FIRST_BATCH);
        $firstRun = new RecordingMetrics();

        $this->consumeUntil($firstRun, static fn (RecordingMetrics $m): bool => 2 * self::FIRST_BATCH === $m->stored + $m->duplicates);

        self::assertSame(2 * self::FIRST_BATCH, $firstRun->stored + $firstRun->duplicates);
        self::assertSame(self::FIRST_BATCH, $this->countEvents());
        self::assertSame(range(1, self::FIRST_BATCH), $this->sequencesByPaging(7));

        // The consumer is stopped now. Events arrive meanwhile, one of the old ones again.
        $this->publishShuffledTwice(self::FIRST_BATCH + 1, self::FIRST_BATCH + self::SECOND_BATCH);
        $this->publishShuffledTwice(self::FIRST_BATCH, self::FIRST_BATCH);
        $deliveries = 2 * self::SECOND_BATCH + 2;
        $secondRun = new RecordingMetrics();

        $this->consumeUntil($secondRun, static fn (RecordingMetrics $m): bool => $deliveries <= $m->stored + $m->duplicates);

        self::assertSame($deliveries, $secondRun->stored + $secondRun->duplicates, 'the restarted consumer got the new messages and none of the committed ones again');
        self::assertSame(range(1, self::FIRST_BATCH + self::SECOND_BATCH), $this->sequencesByPaging(13));
    }

    public function testTheKernelServesTheStoredEventsAndEveryResponseValidatesAgainstTheContract(): void
    {
        $repository = new DbalEventRepository($this->connection);
        $store = new StoreEvent($repository, new SystemClock());
        for ($sequence = 1; $sequence <= 25; ++$sequence) {
            $store->execute(EventFactory::event($sequence, $this->runId));
        }
        IntegrationEnvironment::exportForKernel();
        $kernel = new Kernel('test', false);
        $contracts = new ContractSchemas();
        $cursor = 0;
        $sequences = [];

        do {
            $response = $kernel->handle(Request::create('/api/v1/runs/'.$this->runId.'/events?limit=10&after_sequence='.$cursor));
            $page = json_decode((string) $response->getContent());
            self::assertSame(200, $response->getStatusCode());
            self::assertSame([], $contracts->errorsAgainstOpenApi('EventPage', $page));
            array_push($sequences, ...array_map(static fn (stdClass $item): int => $item->sequence, $page->items));
            $cursor = $page->next_after_sequence;
        } while (null !== $cursor);

        self::assertSame(range(1, 25), $sequences);
        $ready = json_decode((string) $kernel->handle(Request::create('/health/ready'))->getContent());
        self::assertSame('ok', $ready->status);
        self::assertSame([], $contracts->errorsAgainstOpenApi('Health', $ready));
        $bad = $kernel->handle(Request::create('/api/v1/runs/'.$this->runId.'/events?limit=0'));
        self::assertSame(400, $bad->getStatusCode());
        self::assertSame([], $contracts->errorsAgainstSchemaFile('error.schema.json', json_decode((string) $bad->getContent())));
        self::assertStringContainsString('http_requests_total', (string) $kernel->handle(Request::create('/metrics'))->getContent());
    }

    private function publishShuffledTwice(int $fromSequence, int $toSequence): void
    {
        $payloads = [];
        foreach (range($fromSequence, $toSequence) as $sequence) {
            $payloads[] = EventFactory::messageJson($sequence, $this->runId);
            $payloads[] = EventFactory::messageJson($sequence, $this->runId);
        }
        shuffle($payloads);
        foreach ($payloads as $payload) {
            $this->producer->publish($this->runId, $payload);
        }
        $this->producer->flush();
    }

    /** @param callable(RecordingMetrics): bool $done */
    private function consumeUntil(RecordingMetrics $metrics, callable $done): void
    {
        $shutdown = new SwitchableShutdown();
        $heartbeat = new StopWhen(static fn (): bool => $done($metrics), $shutdown, self::TIMEOUT_SECONDS);
        $environment = IntegrationEnvironment::forGroup($this->groupId);
        $stream = new RdKafkaEventStream(KafkaSettings::fromEnvironment($environment), new SystemClock(), new NullLogger());
        $consume = new ConsumeStrategyEvents(
            $stream,
            new StrategyEventMessageParser(),
            new StoreEvent(new DbalEventRepository($this->connection), new SystemClock()),
            new RetryBackoff(),
            $metrics,
            $heartbeat,
            new RecordingPauser(),
            $shutdown,
            new NullLogger(),
        );

        try {
            $consume->run();
        } finally {
            $stream->close();
        }
        self::assertFalse($heartbeat->timedOut, 'the consumer did not reach the expected state in time');
    }

    /** @return list<int> */
    private function sequencesByPaging(int $pageSize): array
    {
        $listing = new ListRunEvents(new DbalEventRepository($this->connection));
        $runId = RunId::fromString($this->runId);
        $sequences = [];
        $cursor = 0;
        do {
            $page = $listing->execute(ListRunEventsQuery::of($runId, $cursor, $pageSize));
            array_push($sequences, ...array_map(static fn (StrategyEvent $event): int => $event->sequence()->toInt(), $page->events()));
            $cursor = $page->nextAfterSequence()?->toInt();
        } while (null !== $cursor);

        return $sequences;
    }

    private function countEvents(): int
    {
        return (int) $this->connection->fetchOne('SELECT count(*) FROM strategy_events WHERE run_id = :run_id', ['run_id' => $this->runId]);
    }
}
