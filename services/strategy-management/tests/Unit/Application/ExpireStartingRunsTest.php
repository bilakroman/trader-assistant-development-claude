<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Application;

use DateTimeImmutable;
use InvalidArgumentException;
use PHPUnit\Framework\TestCase;
use StrategyManagement\Application\RunStoreUnavailable;
use StrategyManagement\Application\StartTimeout;
use StrategyManagement\Domain\RunState;
use StrategyManagement\Domain\StateReason;

final class ExpireStartingRunsTest extends TestCase
{
    public function testARunStillStartingAfterTheTimeoutFailsWithStartTimeoutAndRunStopIsSent(): void
    {
        $fixture = new Fixture(60);
        $runId = $fixture->startedRunId();
        $fixture->clock->advanceSeconds(60);

        $expired = $fixture->expire->execute();

        $run = $fixture->run($runId)->snapshot();
        self::assertSame(1, $expired);
        self::assertSame(RunState::Failed, $run->state);
        self::assertSame(StateReason::StartTimeout, $run->stateReason);
        self::assertSame(['starting 1', 'failed 2'], $fixture->outbox->stateChanges());
        self::assertSame(['run.start '.$runId, 'run.stop '.$runId], $fixture->outbox->commandTypes());
    }

    public function testARunWithinTheTimeoutIsLeftAlone(): void
    {
        $fixture = new Fixture(60);
        $runId = $fixture->startedRunId();
        $fixture->clock->advanceSeconds(59);

        self::assertSame(0, $fixture->expire->execute());
        self::assertSame(RunState::Starting, $fixture->run($runId)->state());
        self::assertCount(2, $fixture->database->outbox);
    }

    public function testARunThatReachedRunningIsNotExpired(): void
    {
        $fixture = new Fixture(60);
        $runId = $fixture->startedRunId();
        $run = $fixture->run($runId);
        $run->confirmRunning($fixture->clock->now());
        $fixture->runs->save($run);
        $fixture->clock->advanceSeconds(600);

        self::assertSame(0, $fixture->expire->execute());
        self::assertSame(RunState::Running, $fixture->run($runId)->state());
    }

    public function testAStoppingRunIsNotExpired(): void
    {
        $fixture = new Fixture(60);
        $runId = $fixture->startedRunId();
        $fixture->stopRun->execute($runId);
        $fixture->clock->advanceSeconds(600);

        self::assertSame(0, $fixture->expire->execute());
        self::assertSame(RunState::Stopping, $fixture->run($runId)->state());
    }

    public function testExpiringTwiceDoesNotRepeatTheEffects(): void
    {
        $fixture = new Fixture(60);
        $fixture->startedRunId();
        $fixture->clock->advanceSeconds(61);
        $fixture->expire->execute();
        $messages = count($fixture->database->outbox);

        self::assertSame(0, $fixture->expire->execute());
        self::assertCount($messages, $fixture->database->outbox);
    }

    public function testLogsAWarningWhenARunTimedOut(): void
    {
        $fixture = new Fixture(60);
        $fixture->startedRunId();
        $fixture->clock->advanceSeconds(61);

        $fixture->expire->execute();

        self::assertCount(1, $fixture->logger->recordsAt('warning'));
    }

    public function testADatabaseOutagePropagates(): void
    {
        $fixture = new Fixture(60);
        $fixture->database->unavailable = true;

        $this->expectException(RunStoreUnavailable::class);

        $fixture->expire->execute();
    }

    public function testTheTimeoutIsAtLeastOneSecond(): void
    {
        $this->expectException(InvalidArgumentException::class);

        new StartTimeout(0);
    }

    public function testTheCutoffIsTheTimeoutBeforeNow(): void
    {
        $now = new DateTimeImmutable('2026-11-13T10:01:00Z');

        self::assertEquals(new DateTimeImmutable('2026-11-13T10:00:00Z'), (new StartTimeout(60))->cutoffAt($now));
        self::assertSame(60, (new StartTimeout(60))->seconds());
    }
}
