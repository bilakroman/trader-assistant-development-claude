<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Application;

use LogicException;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;
use StrategyManagement\Domain\RunState;
use StrategyManagement\Domain\StateReason;

final class HandleExecutorStartedTest extends TestCase
{
    #[DataProvider('activeStates')]
    public function testStopsTheActiveRunWithReasonExecutorRestarted(RunState $state): void
    {
        $fixture = new Fixture();
        $runId = $fixture->startedRunId();
        $run = $fixture->run($runId);
        match ($state) {
            RunState::Starting => null,
            RunState::Running => $run->confirmRunning($fixture->clock->now()),
            RunState::Stopping => $run->requestStop($fixture->clock->now()),
            default => throw new LogicException('not an active state'),
        };
        $fixture->runs->save($run);
        $version = $run->snapshot()->stateVersion->toInt();

        $fixture->handleStarted->execute();

        $after = $fixture->run($runId)->snapshot();
        self::assertSame(RunState::Stopped, $after->state);
        self::assertSame(StateReason::ExecutorRestarted, $after->stateReason);
        self::assertSame($version + 1, $after->stateVersion->toInt());
        self::assertNotNull($after->stoppedAt);
        self::assertContains('stopped '.($version + 1), $fixture->outbox->stateChanges());
    }

    /** @return iterable<string, array{RunState}> */
    public static function activeStates(): iterable
    {
        yield 'starting' => [RunState::Starting];
        yield 'running' => [RunState::Running];
        yield 'stopping' => [RunState::Stopping];
    }

    public function testDoesNothingWhenNoRunIsActive(): void
    {
        $fixture = new Fixture();

        $fixture->handleStarted->execute();

        self::assertSame([], $fixture->database->outbox);
    }

    public function testLeavesTerminalRunsAlone(): void
    {
        $fixture = new Fixture();
        $runId = $fixture->startedRunId();
        $run = $fixture->run($runId);
        $run->markFailed(StateReason::StartRejected, $fixture->clock->now());
        $fixture->runs->save($run);
        $messages = count($fixture->database->outbox);

        $fixture->handleStarted->execute();

        self::assertSame(RunState::Failed, $fixture->run($runId)->state());
        self::assertCount($messages, $fixture->database->outbox);
    }

    public function testNoCommandIsSentBecauseTheNewExecutorHoldsNoRuns(): void
    {
        $fixture = new Fixture();
        $runId = $fixture->startedRunId();

        $fixture->handleStarted->execute();

        self::assertSame(['run.start '.$runId], $fixture->outbox->commandTypes());
    }
}
