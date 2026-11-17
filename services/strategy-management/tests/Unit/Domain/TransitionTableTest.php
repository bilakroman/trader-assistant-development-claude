<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Domain;

use DateTimeImmutable;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;
use StrategyManagement\Domain\IllegalRunTransition;
use StrategyManagement\Domain\Run;
use StrategyManagement\Domain\RunSnapshot;
use StrategyManagement\Domain\RunState;
use StrategyManagement\Domain\StateReason;
use StrategyManagement\Tests\Support\RunFactory;

/**
 * The transition table of commands.md, "Run life cycle in strategy-management", one case per (event, from state).
 * Allowed cases name the state and reason the run must reach; every other case must raise IllegalRunTransition and
 * leave the run untouched.
 */
final class TransitionTableTest extends TestCase
{
    private const ALL_STATES = [RunState::Starting, RunState::Running, RunState::Stopping, RunState::Stopped, RunState::Failed];

    /** Row 2: `run.status` running. */
    #[DataProvider('rowRunningStatus')]
    public function testRowRunStatusRunning(RunState $from, ?RunState $to): void
    {
        $this->assertTransition($from, $to, null, static fn (Run $run, DateTimeImmutable $at) => $run->confirmRunning($at));
    }

    /** @return iterable<string, array{RunState, ?RunState}> */
    public static function rowRunningStatus(): iterable
    {
        return self::cases([RunState::Starting->value => RunState::Running]);
    }

    /** Row 3: stop request. */
    #[DataProvider('rowStopRequest')]
    public function testRowStopRequest(RunState $from, ?RunState $to): void
    {
        $this->assertTransition($from, $to, null, static fn (Run $run, DateTimeImmutable $at) => $run->requestStop($at));
    }

    /** @return iterable<string, array{RunState, ?RunState}> */
    public static function rowStopRequest(): iterable
    {
        return self::cases([RunState::Starting->value => RunState::Stopping, RunState::Running->value => RunState::Stopping]);
    }

    /** Row 4: `run.status` stopped, with the reason of the status. */
    #[DataProvider('rowStoppedStatus')]
    public function testRowRunStatusStopped(RunState $from, ?RunState $to): void
    {
        $this->assertTransition($from, $to, StateReason::UserRequest, static fn (Run $run, DateTimeImmutable $at) => $run->markStopped(StateReason::UserRequest, $at));
    }

    /** @return iterable<string, array{RunState, ?RunState}> */
    public static function rowStoppedStatus(): iterable
    {
        return self::cases([
            RunState::Stopping->value => RunState::Stopped,
            RunState::Running->value => RunState::Stopped,
            RunState::Starting->value => RunState::Stopped,
        ]);
    }

    /** Row 5: `run.status` failed, with the reason of the status. */
    #[DataProvider('rowFailedStatus')]
    public function testRowRunStatusFailed(RunState $from, ?RunState $to): void
    {
        $this->assertTransition($from, $to, StateReason::ProcessExited, static fn (Run $run, DateTimeImmutable $at) => $run->markFailed(StateReason::ProcessExited, $at));
    }

    /** @return iterable<string, array{RunState, ?RunState}> */
    public static function rowFailedStatus(): iterable
    {
        return self::cases([
            RunState::Starting->value => RunState::Failed,
            RunState::Running->value => RunState::Failed,
            RunState::Stopping->value => RunState::Failed,
        ]);
    }

    /** Row 6: no `running` within the start timeout. */
    #[DataProvider('rowStartTimeout')]
    public function testRowStartTimeout(RunState $from, ?RunState $to): void
    {
        $this->assertTransition($from, $to, StateReason::StartTimeout, static fn (Run $run, DateTimeImmutable $at) => $run->expireStart($at));
    }

    /** @return iterable<string, array{RunState, ?RunState}> */
    public static function rowStartTimeout(): iterable
    {
        return self::cases([RunState::Starting->value => RunState::Failed]);
    }

    /** Row 7: `executor.started`. */
    #[DataProvider('rowExecutorStarted')]
    public function testRowExecutorStarted(RunState $from, ?RunState $to): void
    {
        $this->assertTransition($from, $to, StateReason::ExecutorRestarted, static fn (Run $run, DateTimeImmutable $at) => $run->executorRestarted($at));
    }

    /** @return iterable<string, array{RunState, ?RunState}> */
    public static function rowExecutorStarted(): iterable
    {
        return self::cases([
            RunState::Starting->value => RunState::Stopped,
            RunState::Running->value => RunState::Stopped,
            RunState::Stopping->value => RunState::Stopped,
        ]);
    }

    /**
     * @param array<string, RunState> $allowed target state per allowed source state
     *
     * @return iterable<string, array{RunState, ?RunState}>
     */
    private static function cases(array $allowed): iterable
    {
        foreach (self::ALL_STATES as $from) {
            $to = $allowed[$from->value] ?? null;

            yield sprintf('%s %s', $from->value, null === $to ? 'is illegal' : '-> '.$to->value) => [$from, $to];
        }
    }

    /** @param callable(Run, DateTimeImmutable): void $transition */
    private function assertTransition(RunState $from, ?RunState $to, ?StateReason $reason, callable $transition): void
    {
        $at = new DateTimeImmutable('2026-11-13T10:05:00Z');
        $run = RunFactory::inState($from);
        $before = $run->snapshot();

        if (null === $to) {
            $this->assertIllegal($run, $before, $transition, $at);

            return;
        }

        $transition($run, $at);
        $after = $run->snapshot();
        self::assertSame($to, $after->state);
        self::assertSame($reason, $after->stateReason);
        self::assertSame($before->stateVersion->toInt() + 1, $after->stateVersion->toInt());
        self::assertEquals($at, $after->updatedAt);
        $events = $run->pullEvents();
        self::assertCount(1, $events);
        self::assertSame($from, $events[0]->previous);
        self::assertEquals($after, $events[0]->run);
    }

    /** @param callable(Run, DateTimeImmutable): void $transition */
    private function assertIllegal(Run $run, RunSnapshot $before, callable $transition, DateTimeImmutable $at): void
    {
        try {
            $transition($run, $at);
        } catch (IllegalRunTransition) {
            self::assertEquals($before, $run->snapshot(), 'an illegal transition changes nothing');
            self::assertSame([], $run->pullEvents(), 'an illegal transition records no event');

            return;
        }
        self::fail('the transition must be illegal');
    }
}
