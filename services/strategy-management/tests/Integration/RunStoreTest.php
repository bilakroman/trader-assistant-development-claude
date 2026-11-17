<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Integration;

use DateTimeImmutable;
use Doctrine\DBAL\Connection;
use PHPUnit\Framework\TestCase;
use StrategyManagement\Adapters\Persistence\ConnectionFactory;
use StrategyManagement\Adapters\Persistence\Database;
use StrategyManagement\Adapters\Persistence\DatabaseReadiness;
use StrategyManagement\Adapters\Persistence\DatabaseSettings;
use StrategyManagement\Adapters\Persistence\DbalOutbox;
use StrategyManagement\Adapters\Persistence\DbalRunRepository;
use StrategyManagement\Adapters\Persistence\DbalTransactionManager;
use StrategyManagement\Adapters\Persistence\MigrationFiles;
use StrategyManagement\Adapters\Persistence\MigrationRunner;
use StrategyManagement\Application\OutgoingDestination;
use StrategyManagement\Application\OutgoingMessage;
use StrategyManagement\Application\RunAlreadyActive;
use StrategyManagement\Domain\Run;
use StrategyManagement\Domain\RunId;
use StrategyManagement\Domain\RunState;
use StrategyManagement\Domain\StateReason;
use StrategyManagement\Tests\Support\IntegrationEnvironment;
use StrategyManagement\Tests\Support\RunFactory;

/** The repository, the outbox and the migrations against the compose PostgreSQL, with the service's own account. */
final class RunStoreTest extends TestCase
{
    private Connection $connection;
    private DbalRunRepository $runs;
    private DbalOutbox $outbox;
    private DbalTransactionManager $transactions;

    protected function setUp(): void
    {
        $this->connection = ConnectionFactory::create(DatabaseSettings::fromEnvironment(IntegrationEnvironment::forGroup('unused')));
        (new MigrationRunner($this->connection, new MigrationFiles(dirname(__DIR__, 2).'/migrations')))->migrate();
        $this->clean();
        $database = new Database($this->connection);
        $this->runs = new DbalRunRepository($database);
        $this->outbox = new DbalOutbox($database);
        $this->transactions = new DbalTransactionManager($database);
    }

    protected function tearDown(): void
    {
        $this->clean();
    }

    public function testMigrationsAreAppliedOnceAndTheDatabaseIsReady(): void
    {
        $files = new MigrationFiles(dirname(__DIR__, 2).'/migrations');

        self::assertSame([], (new MigrationRunner($this->connection, $files))->migrate());
        self::assertTrue((new DatabaseReadiness($this->connection, $files))->isReady());
    }

    public function testARunSurvivesTheRoundTrip(): void
    {
        $run = RunFactory::starting();
        $run->confirmRunning(new DateTimeImmutable('2026-11-13T10:00:01.123Z'));
        $run->markFailed(StateReason::ProcessExited, new DateTimeImmutable('2026-11-13T10:00:09.500Z'));
        $this->runs->add($run);

        $read = $this->runs->find(RunId::fromString(RunFactory::RUN_ID));

        self::assertNotNull($read);
        self::assertEquals($run->snapshot(), $read->snapshot());
    }

    public function testOnlyOneRunCanBeActive(): void
    {
        $this->runs->add(RunFactory::starting());

        $this->expectException(RunAlreadyActive::class);

        $this->runs->add(RunFactory::starting(null, '11111111-1111-4111-8111-111111111111'));
    }

    public function testATerminalRunMakesRoomForANewActiveRun(): void
    {
        $first = RunFactory::starting();
        $this->runs->add($first);
        $first->markFailed(null, new DateTimeImmutable('2026-11-13T10:00:05Z'));
        $this->runs->save($first);

        $this->runs->add(RunFactory::starting(null, '11111111-1111-4111-8111-111111111111'));

        self::assertSame('11111111-1111-4111-8111-111111111111', $this->runs->findActiveForUpdate()?->id()->toString());
    }

    public function testLatestIsTheMostRecentlyCreatedRun(): void
    {
        $first = RunFactory::starting();
        $this->runs->add($first);
        $first->markStopped(null, new DateTimeImmutable('2026-11-13T10:00:05Z'));
        $this->runs->save($first);
        $second = RunFactory::starting(new DateTimeImmutable('2026-11-13T10:01:00Z'), '11111111-1111-4111-8111-111111111111');
        $this->runs->add($second);

        self::assertSame('11111111-1111-4111-8111-111111111111', $this->runs->latest()?->id()->toString());
    }

    public function testStartingRunsOlderThanTheCutoffAreFound(): void
    {
        $this->runs->add(RunFactory::starting());

        self::assertCount(0, $this->runs->startingCreatedAtOrBeforeForUpdate(new DateTimeImmutable('2026-11-13T09:59:59Z')));
        self::assertCount(1, $this->runs->startingCreatedAtOrBeforeForUpdate(new DateTimeImmutable('2026-11-13T10:00:00Z')));
    }

    public function testOutboxMessagesComeBackInCommitOrderAndLeaveWhenSent(): void
    {
        foreach (['a', 'b', 'c'] as $name) {
            $this->outbox->record(new OutgoingMessage(OutgoingDestination::RunStates, 'key', '00000000-0000-4000-8000-00000000000'.(ord($name) - 96), '{"n":"'.$name.'"}'));
        }

        $pending = $this->outbox->oldestPending(2);

        self::assertCount(2, $pending);
        self::assertSame(3, $this->outbox->pendingCount());
        $this->outbox->markSent($pending[0]->sequence());
        self::assertSame(2, $this->outbox->pendingCount());
        self::assertSame($pending[1]->sequence(), $this->outbox->oldestPending(1)[0]->sequence());
    }

    public function testATransactionRollsTheRunBackWithItsOutboxRow(): void
    {
        try {
            $this->transactions->run(function (): void {
                $this->runs->add(RunFactory::starting());
                $this->outbox->record(new OutgoingMessage(OutgoingDestination::RunStates, 'key', '00000000-0000-4000-8000-000000000001', '{}'));

                throw new \RuntimeException('abort');
            });
            self::fail('expected the abort');
        } catch (\RuntimeException) {
            self::assertNull($this->runs->latest());
            self::assertSame(0, $this->outbox->pendingCount());
        }
    }

    public function testAStoppedRunKeepsItsReasonAndStopTime(): void
    {
        $run = RunFactory::inState(RunState::Running);
        $run->markStopped(StateReason::Shutdown, new DateTimeImmutable('2026-11-13T10:09:00Z'));
        $this->runs->add($run);

        $read = $this->runs->find(RunId::fromString(RunFactory::RUN_ID))?->snapshot();

        self::assertSame(StateReason::Shutdown, $read?->stateReason);
        self::assertEquals(new DateTimeImmutable('2026-11-13T10:09:00Z'), $read?->stoppedAt);
    }

    private function clean(): void
    {
        $this->connection->executeStatement('DELETE FROM outbox');
        $this->connection->executeStatement('DELETE FROM runs');
    }
}
