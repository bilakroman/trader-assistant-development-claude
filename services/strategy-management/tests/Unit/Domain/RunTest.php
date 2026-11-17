<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Domain;

use DateTimeImmutable;
use PHPUnit\Framework\TestCase;
use StrategyManagement\Domain\Instrument;
use StrategyManagement\Domain\Run;
use StrategyManagement\Domain\RunId;
use StrategyManagement\Domain\RunMode;
use StrategyManagement\Domain\RunState;
use StrategyManagement\Domain\StateReason;
use StrategyManagement\Domain\StrategyId;
use StrategyManagement\Domain\Timeframe;
use StrategyManagement\Tests\Support\RunFactory;

/** Row 1 of the transition table and the bookkeeping that every transition shares. */
final class RunTest extends TestCase
{
    private const T0 = '2026-11-13T10:00:00Z';

    /** Row 1: start request, (none) -> starting. */
    public function testRowStartRequestCreatesAStartingRunAtVersionOne(): void
    {
        $at = new DateTimeImmutable(self::T0);

        $run = Run::requestStart(RunId::fromString(RunFactory::RUN_ID), StrategyId::fromString('every-fifth-candle'), Instrument::fromString('EURUSD'), Timeframe::M5, RunMode::Live, $at);

        $snapshot = $run->snapshot();
        self::assertSame(RunState::Starting, $snapshot->state);
        self::assertNull($snapshot->stateReason);
        self::assertSame(1, $snapshot->stateVersion->toInt());
        self::assertEquals($at, $snapshot->createdAt);
        self::assertEquals($at, $snapshot->updatedAt);
        self::assertNull($snapshot->startedAt);
        self::assertNull($snapshot->stoppedAt);
        $events = $run->pullEvents();
        self::assertCount(1, $events);
        self::assertNull($events[0]->previous);
        self::assertSame(RunState::Starting, $events[0]->run->state);
    }

    public function testEveryChangeIncrementsTheStateVersionByOne(): void
    {
        $run = RunFactory::starting();

        $run->confirmRunning(new DateTimeImmutable('2026-11-13T10:00:01Z'));
        $run->requestStop(new DateTimeImmutable('2026-11-13T10:00:02Z'));
        $run->markStopped(StateReason::UserRequest, new DateTimeImmutable('2026-11-13T10:00:03Z'));

        self::assertSame([2, 3, 4], array_map(static fn ($event): int => $event->run->stateVersion->toInt(), $run->pullEvents()));
        self::assertSame(4, $run->snapshot()->stateVersion->toInt());
    }

    public function testRunningRecordsStartedAtAndClearsTheReason(): void
    {
        $run = RunFactory::starting();
        $at = new DateTimeImmutable('2026-11-13T10:00:01Z');

        $run->confirmRunning($at);

        self::assertEquals($at, $run->snapshot()->startedAt);
        self::assertNull($run->snapshot()->stoppedAt);
        self::assertNull($run->snapshot()->stateReason);
    }

    public function testATerminalStateRecordsStoppedAtAndKeepsStartedAt(): void
    {
        $run = RunFactory::inState(RunState::Running);
        $startedAt = $run->snapshot()->startedAt;
        $at = new DateTimeImmutable('2026-11-13T10:09:00Z');

        $run->markStopped(StateReason::Shutdown, $at);

        self::assertEquals($at, $run->snapshot()->stoppedAt);
        self::assertEquals($startedAt, $run->snapshot()->startedAt);
        self::assertSame(StateReason::Shutdown, $run->snapshot()->stateReason);
    }

    public function testAStatusWithoutReasonLeavesTheReasonEmpty(): void
    {
        $run = RunFactory::inState(RunState::Running);

        $run->markFailed(null, new DateTimeImmutable('2026-11-13T10:09:00Z'));

        self::assertNull($run->snapshot()->stateReason);
    }

    public function testPulledEventsAreHandedOverOnce(): void
    {
        $run = RunFactory::starting();
        $run->requestStop(new DateTimeImmutable('2026-11-13T10:00:01Z'));

        self::assertCount(1, $run->pullEvents());
        self::assertSame([], $run->pullEvents());
    }

    public function testARestoredRunRecordsNoEventAndContinuesItsVersion(): void
    {
        $stored = RunFactory::inState(RunState::Running)->snapshot();

        $run = Run::restore($stored);
        self::assertSame([], $run->pullEvents());
        $run->requestStop(new DateTimeImmutable('2026-11-13T10:00:05Z'));

        self::assertSame($stored->stateVersion->toInt() + 1, $run->snapshot()->stateVersion->toInt());
    }

    public function testExposesItsIdentityStateAndCreationTime(): void
    {
        $run = RunFactory::inState(RunState::Stopping);

        self::assertSame(RunFactory::RUN_ID, $run->id()->toString());
        self::assertSame(RunState::Stopping, $run->state());
        self::assertEquals(new DateTimeImmutable(self::T0), $run->createdAt());
    }
}
