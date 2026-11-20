<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Application;

use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;
use StrategyManagement\Application\ExecutorState;
use StrategyManagement\Application\ExecutorStatus;
use StrategyManagement\Application\RunStoreUnavailable;
use StrategyManagement\Domain\RunId;
use StrategyManagement\Domain\RunState;
use StrategyManagement\Domain\StateReason;

final class ApplyExecutorStatusTest extends TestCase
{
    private const OTHER_RUN = '11111111-1111-4111-8111-111111111111';

    public function testRunningMovesAStartingRunToRunning(): void
    {
        $fixture = new Fixture();
        $runId = $fixture->startedRunId();

        $fixture->applyStatus->execute($this->executorStatus($runId, ExecutorState::Running));

        $run = $fixture->run($runId)->snapshot();
        self::assertSame(RunState::Running, $run->state);
        self::assertSame(2, $run->stateVersion->toInt());
        self::assertNotNull($run->startedAt);
        self::assertSame(['starting 1', 'running 2'], $fixture->outbox->stateChanges());
        self::assertSame(['run.start '.$runId], $fixture->outbox->commandTypes(), 'no command is sent for a normal running status');
    }

    public function testStoppedCarriesTheReasonOfTheStatus(): void
    {
        $fixture = new Fixture();
        $runId = $fixture->startedRunId();
        $fixture->stopRun->execute($runId);

        $fixture->applyStatus->execute($this->executorStatus($runId, ExecutorState::Stopped, StateReason::UserRequest));

        $run = $fixture->run($runId)->snapshot();
        self::assertSame(RunState::Stopped, $run->state);
        self::assertSame(StateReason::UserRequest, $run->stateReason);
        self::assertNotNull($run->stoppedAt);
    }

    public function testFailedCarriesTheReasonOfTheStatus(): void
    {
        $fixture = new Fixture();
        $runId = $fixture->startedRunId();

        $fixture->applyStatus->execute($this->executorStatus($runId, ExecutorState::Failed, StateReason::StartRejected));

        $run = $fixture->run($runId)->snapshot();
        self::assertSame(RunState::Failed, $run->state);
        self::assertSame(StateReason::StartRejected, $run->stateReason);
    }

    /** Rule 3 of commands.md: a status that does not fit is logged at warning level and ignored. */
    #[DataProvider('statusesThatDoNotFit')]
    public function testAStatusThatDoesNotFitIsLoggedAsAWarningAndIgnored(RunState $current, ExecutorState $status): void
    {
        $fixture = new Fixture();
        $runId = $fixture->startedRunId();
        $this->moveTo($fixture, $runId, $current);
        $before = $fixture->run($runId)->snapshot();
        $messages = count($fixture->database->outbox);

        $fixture->applyStatus->execute($this->executorStatus($runId, $status, StateReason::ProcessExited));

        self::assertEquals($before, $fixture->run($runId)->snapshot());
        self::assertCount(1, $fixture->logger->recordsAt('warning'));
        self::assertSame($messages, count($fixture->database->outbox) - $this->stopsSentFor($current, $status));
    }

    /** @return iterable<string, array{RunState, ExecutorState}> */
    public static function statusesThatDoNotFit(): iterable
    {
        yield 'running for a running run' => [RunState::Running, ExecutorState::Running];
        yield 'running for a stopping run' => [RunState::Stopping, ExecutorState::Running];
        yield 'running for a stopped run' => [RunState::Stopped, ExecutorState::Running];
        yield 'running for a failed run' => [RunState::Failed, ExecutorState::Running];
        yield 'stopped for a stopped run' => [RunState::Stopped, ExecutorState::Stopped];
        yield 'stopped for a failed run' => [RunState::Failed, ExecutorState::Stopped];
        yield 'failed for a stopped run' => [RunState::Stopped, ExecutorState::Failed];
        yield 'failed for a failed run' => [RunState::Failed, ExecutorState::Failed];
    }

    public function testALateRunningForAStoppedRunSendsRunStop(): void
    {
        $fixture = new Fixture();
        $runId = $fixture->startedRunId();
        $fixture->stopRun->execute($runId);
        $fixture->applyStatus->execute($this->executorStatus($runId, ExecutorState::Stopped, StateReason::UserRequest));
        $commandsBefore = $fixture->outbox->commandTypes();

        $fixture->applyStatus->execute($this->executorStatus($runId, ExecutorState::Running));

        self::assertSame([...$commandsBefore, 'run.stop '.$runId], $fixture->outbox->commandTypes());
        self::assertSame(RunState::Stopped, $fixture->run($runId)->state());
    }

    public function testALateRunningForATimedOutRunSendsRunStopSoNoOrphanRemains(): void
    {
        $fixture = new Fixture();
        $runId = $fixture->startedRunId();
        $fixture->clock->advanceSeconds(61);
        $fixture->expire->execute();
        $stopsBefore = count(array_filter($fixture->outbox->commandTypes(), static fn (string $line): bool => str_starts_with($line, 'run.stop')));

        $fixture->applyStatus->execute($this->executorStatus($runId, ExecutorState::Running));

        $stopsAfter = count(array_filter($fixture->outbox->commandTypes(), static fn (string $line): bool => str_starts_with($line, 'run.stop')));
        self::assertSame($stopsBefore + 1, $stopsAfter);
        self::assertSame(RunState::Failed, $fixture->run($runId)->state());
    }

    public function testRunningForAStoppingRunSendsNothing(): void
    {
        $fixture = new Fixture();
        $runId = $fixture->startedRunId();
        $fixture->stopRun->execute($runId);
        $commandsBefore = $fixture->outbox->commandTypes();

        $fixture->applyStatus->execute($this->executorStatus($runId, ExecutorState::Running));

        self::assertSame($commandsBefore, $fixture->outbox->commandTypes());
    }

    public function testAStatusForAnUnknownRunIsLoggedAsAWarningAndIgnored(): void
    {
        $fixture = new Fixture();

        $fixture->applyStatus->execute($this->executorStatus(self::OTHER_RUN, ExecutorState::Running));

        self::assertCount(1, $fixture->logger->recordsAt('warning'));
        self::assertSame([], $fixture->database->outbox);
    }

    public function testADatabaseOutagePropagatesSoTheMessageCanBeRetried(): void
    {
        $fixture = new Fixture();
        $runId = $fixture->startedRunId();
        $fixture->database->unavailable = true;

        $this->expectException(RunStoreUnavailable::class);

        $fixture->applyStatus->execute($this->executorStatus($runId, ExecutorState::Running));
    }

    /** Only `running` for a terminal run is answered, with one run.stop. */
    private function stopsSentFor(RunState $current, ExecutorState $status): int
    {
        return ExecutorState::Running === $status && $current->isTerminal() ? 1 : 0;
    }

    private function executorStatus(string $runId, ExecutorState $state, ?StateReason $reason = null): ExecutorStatus
    {
        return new ExecutorStatus('c5a6e3f4-9dab-4b0c-9e2f-3a4b5c6d7e8f', RunId::fromString($runId), $state, $reason);
    }

    private function moveTo(Fixture $fixture, string $runId, RunState $state): void
    {
        $run = $fixture->run($runId);
        $at = $fixture->clock->now();
        match ($state) {
            RunState::Starting => null,
            RunState::Running => $run->confirmRunning($at),
            RunState::Stopping => $run->requestStop($at),
            RunState::Stopped => $run->markStopped(null, $at),
            RunState::Failed => $run->markFailed(null, $at),
        };
        $fixture->runs->save($run);
    }
}
