<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Integration;

use DateTimeImmutable;
use Doctrine\DBAL\Connection;
use PHPUnit\Framework\TestCase;
use StrategyOutcomes\Adapters\Persistence\ConnectionFactory;
use StrategyOutcomes\Adapters\Persistence\DatabaseReadiness;
use StrategyOutcomes\Adapters\Persistence\DatabaseSettings;
use StrategyOutcomes\Adapters\Persistence\DbalEventRepository;
use StrategyOutcomes\Adapters\Persistence\MigrationFiles;
use StrategyOutcomes\Adapters\Persistence\MigrationRunner;
use StrategyOutcomes\Application\EventNotStorable;
use StrategyOutcomes\Application\EventStoreUnavailable;
use StrategyOutcomes\Application\StoreOutcome;
use StrategyOutcomes\Domain\EventDetails;
use StrategyOutcomes\Domain\EventId;
use StrategyOutcomes\Domain\EventText;
use StrategyOutcomes\Domain\EventTime;
use StrategyOutcomes\Domain\EventType;
use StrategyOutcomes\Domain\RunId;
use StrategyOutcomes\Domain\Sequence;
use StrategyOutcomes\Domain\StrategyEvent;
use StrategyOutcomes\Domain\StrategyId;
use StrategyOutcomes\Tests\Support\EventFactory;
use StrategyOutcomes\Tests\Support\IntegrationEnvironment;

/** The repository and the migrations against the compose PostgreSQL, with the service's own account. */
final class EventRepositoryTest extends TestCase
{
    private Connection $connection;
    private DbalEventRepository $repository;
    private string $runId;

    protected function setUp(): void
    {
        $this->connection = ConnectionFactory::create(DatabaseSettings::fromEnvironment(IntegrationEnvironment::forGroup('unused')));
        (new MigrationRunner($this->connection, new MigrationFiles(dirname(__DIR__, 2).'/migrations')))->migrate();
        $this->repository = new DbalEventRepository($this->connection);
        $this->runId = $this->newRunId();
    }

    protected function tearDown(): void
    {
        $this->connection->executeStatement('DELETE FROM strategy_events WHERE run_id = :run_id', ['run_id' => $this->runId]);
    }

    public function testMigrationsAreAppliedOnceAndTheDatabaseIsReady(): void
    {
        $files = new MigrationFiles(dirname(__DIR__, 2).'/migrations');

        $appliedAgain = (new MigrationRunner($this->connection, $files))->migrate();

        self::assertSame([], $appliedAgain);
        self::assertTrue((new DatabaseReadiness($this->connection, $files))->isReady());
    }

    public function testAnEventIsStoredOnceAndTheSecondDeliveryIsADuplicate(): void
    {
        $event = EventFactory::event(1, $this->runId);
        $storedAt = new DateTimeImmutable('2026-11-13T10:00:00Z');

        $first = $this->repository->store($event, $storedAt);
        $second = $this->repository->store($event, $storedAt);

        self::assertSame(StoreOutcome::Stored, $first);
        self::assertSame(StoreOutcome::Duplicate, $second);
        self::assertSame(1, $this->countEvents());
    }

    public function testAnotherEventIdForTheSameRunAndSequenceIsAlsoADuplicate(): void
    {
        $this->repository->store(EventFactory::event(1, $this->runId), new DateTimeImmutable());
        $other = new StrategyEvent(
            EventId::fromString('00000000-0000-5000-8000-000000000001'),
            RunId::fromString($this->runId),
            StrategyId::fromString('every-fifth-candle'),
            Sequence::of(1),
            EventTime::fromString('2026-01-05T05:04:00Z'),
            EventType::Marker,
            EventText::fromString('x'),
            null,
        );

        self::assertSame(StoreOutcome::Duplicate, $this->repository->store($other, new DateTimeImmutable()));
    }

    public function testEventsComeBackOrderedBySequenceAfterTheCursor(): void
    {
        foreach ([5, 3, 1, 4, 2] as $sequence) {
            $this->repository->store(EventFactory::event($sequence, $this->runId), new DateTimeImmutable());
        }

        $events = $this->repository->findAfter(RunId::fromString($this->runId), 1, 3);

        self::assertSame([2, 3, 4], array_map(static fn (StrategyEvent $event): int => $event->sequence()->toInt(), $events));
    }

    public function testDetailsAndTimesSurviveTheRoundTripIncludingUnknownFields(): void
    {
        $details = '{"instrument":"EURUSD","price":"1.08371","note":{"score":0.5,"tags":["a","é"],"none":null,"empty":{}},"list":[]}';
        $event = new StrategyEvent(
            EventId::fromString(EventFactory::eventId($this->runId, 1)),
            RunId::fromString($this->runId),
            StrategyId::fromString('every-fifth-candle'),
            Sequence::of(1),
            EventTime::fromString('2026-01-05T05:04:00.123456Z'),
            EventType::Buy,
            EventText::fromString('héllo "quoted" / slash'),
            EventDetails::fromStoredJson($details),
        );
        $this->repository->store($event, new DateTimeImmutable());

        [$read] = $this->repository->findAfter(RunId::fromString($this->runId), 0, 10);

        self::assertSame('2026-01-05T05:04:00.123456Z', $read->eventTime()->toString());
        self::assertSame('BUY', $read->type()->value);
        self::assertSame('héllo "quoted" / slash', $read->text()->toString());
        self::assertEquals(json_decode($details), json_decode((string) $read->details()?->toJson()));
        self::assertStringContainsString('"empty":{}', (string) $read->details()?->toJson());
        self::assertStringContainsString('"list":[]', (string) $read->details()?->toJson());
    }

    public function testEventWithoutDetailsComesBackWithoutDetails(): void
    {
        $this->repository->store(EventFactory::event(1, $this->runId, null), new DateTimeImmutable());

        [$read] = $this->repository->findAfter(RunId::fromString($this->runId), 0, 10);

        self::assertNull($read->details());
    }

    public function testDetailsTheDatabaseCannotHoldAreRejectedForGood(): void
    {
        $event = new StrategyEvent(
            EventId::fromString(EventFactory::eventId($this->runId, 1)),
            RunId::fromString($this->runId),
            StrategyId::fromString('every-fifth-candle'),
            Sequence::of(1),
            EventTime::fromString('2026-01-05T05:04:00Z'),
            EventType::Marker,
            EventText::fromString('text'),
            EventDetails::fromStoredJson('{"note":"a\\u0000b"}'),
        );

        $this->expectException(EventNotStorable::class);

        $this->repository->store($event, new DateTimeImmutable());
    }

    public function testAnUnreachableDatabaseIsReportedAsUnavailable(): void
    {
        $unreachable = new DbalEventRepository(ConnectionFactory::create(DatabaseSettings::fromEnvironment(
            new \StrategyOutcomes\Adapters\Config\Environment([
                'DATABASE_HOST' => '127.0.0.1',
                'DATABASE_PORT' => '1',
                'DATABASE_NAME' => 'strategy_outcomes',
                'DATABASE_USER' => 'strategy_outcomes',
                'DATABASE_PASSWORD_FILE' => (getenv('SECRETS_DIR') ?: '/run/secrets').'/db_strategy_outcomes_password',
            ]),
        )));

        $this->expectException(EventStoreUnavailable::class);

        $unreachable->store(EventFactory::event(1, $this->runId), new DateTimeImmutable());
    }

    public function testAnotherDatabaseIsNotReachableWithTheServiceAccount(): void
    {
        $other = ConnectionFactory::create(DatabaseSettings::fromEnvironment(new \StrategyOutcomes\Adapters\Config\Environment([
            'DATABASE_HOST' => getenv('DATABASE_HOST') ?: 'postgres',
            'DATABASE_NAME' => 'strategy_management',
            'DATABASE_USER' => 'strategy_outcomes',
            'DATABASE_PASSWORD_FILE' => (getenv('SECRETS_DIR') ?: '/run/secrets').'/db_strategy_outcomes_password',
        ])));

        $this->expectException(\Doctrine\DBAL\Exception::class);

        $other->executeQuery('SELECT 1');
    }

    private function countEvents(): int
    {
        return (int) $this->connection->fetchOne('SELECT count(*) FROM strategy_events WHERE run_id = :run_id', ['run_id' => $this->runId]);
    }

    private function newRunId(): string
    {
        $hex = bin2hex(random_bytes(16));

        return sprintf('%s-%s-4%s-8%s-%s', substr($hex, 0, 8), substr($hex, 8, 4), substr($hex, 13, 3), substr($hex, 17, 3), substr($hex, 20, 12));
    }
}
