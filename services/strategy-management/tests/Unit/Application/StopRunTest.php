<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Application;

use PHPUnit\Framework\TestCase;
use RuntimeException;
use StrategyManagement\Application\RunNotFound;
use StrategyManagement\Domain\InvalidRunValue;
use StrategyManagement\Domain\RunState;
use StrategyManagement\Domain\StateReason;

final class StopRunTest extends TestCase
{
    public function testAStartingRunMovesToStoppingAndRecordsRunStop(): void
    {
        $fixture = new Fixture();
        $runId = $fixture->startedRunId();

        $run = $fixture->stopRun->execute($runId);

        self::assertSame(RunState::Stopping, $run->state);
        self::assertSame(2, $run->stateVersion->toInt());
        self::assertSame(['starting 1', 'stopping 2'], $fixture->outbox->stateChanges());
        self::assertSame(['run.start '.$runId, 'run.stop '.$runId], $fixture->outbox->commandTypes());
    }

    public function testARunningRunMovesToStopping(): void
    {
        $fixture = new Fixture();
        $runId = $fixture->startedRunId();
        $running = $fixture->run($runId);
        $running->confirmRunning($fixture->clock->now());
        $fixture->runs->save($running);

        $run = $fixture->stopRun->execute($runId);

        self::assertSame(RunState::Stopping, $run->state);
        self::assertSame(['run.start '.$runId, 'run.stop '.$runId], $fixture->outbox->commandTypes());
    }

    public function testRepeatingTheStopOfAStoppingRunResendsRunStopWithoutAStateChange(): void
    {
        $fixture = new Fixture();
        $runId = $fixture->startedRunId();
        $fixture->stopRun->execute($runId);

        $run = $fixture->stopRun->execute($runId);

        self::assertSame(RunState::Stopping, $run->state);
        self::assertSame(2, $run->stateVersion->toInt(), 'no new state version');
        self::assertSame(['starting 1', 'stopping 2'], $fixture->outbox->stateChanges());
        self::assertSame(['run.start '.$runId, 'run.stop '.$runId, 'run.stop '.$runId], $fixture->outbox->commandTypes());
    }

    public function testStoppingATerminalRunIsANoOp(): void
    {
        $fixture = new Fixture();
        $runId = $fixture->startedRunId();
        $stopped = $fixture->run($runId);
        $stopped->markStopped(StateReason::UserRequest, $fixture->clock->now());
        $fixture->runs->save($stopped);
        $messagesBefore = count($fixture->database->outbox);

        $run = $fixture->stopRun->execute($runId);

        self::assertSame(RunState::Stopped, $run->state);
        self::assertSame(StateReason::UserRequest, $run->stateReason);
        self::assertSame(2, $run->stateVersion->toInt());
        self::assertCount($messagesBefore, $fixture->database->outbox, 'nothing is sent for a terminal run');
    }

    public function testStoppingAFailedRunIsANoOp(): void
    {
        $fixture = new Fixture();
        $runId = $fixture->startedRunId();
        $failed = $fixture->run($runId);
        $failed->markFailed(StateReason::StartRejected, $fixture->clock->now());
        $fixture->runs->save($failed);
        $messagesBefore = count($fixture->database->outbox);

        $run = $fixture->stopRun->execute($runId);

        self::assertSame(RunState::Failed, $run->state);
        self::assertCount($messagesBefore, $fixture->database->outbox);
    }

    public function testAnUnknownRunIsNotFound(): void
    {
        $this->expectException(RunNotFound::class);

        (new Fixture())->stopRun->execute('6f1c2a9e-3b7d-4c55-9a51-2d0f8e4b7c11');
    }

    public function testAMalformedIdIsRefused(): void
    {
        $this->expectException(InvalidRunValue::class);

        (new Fixture())->stopRun->execute('not-a-uuid');
    }

    public function testAFailedOutboxWriteLeavesTheRunUntouched(): void
    {
        $fixture = new Fixture();
        $runId = $fixture->startedRunId();
        $fixture->outbox->failRecordingAfter = 2;

        try {
            $fixture->stopRun->execute($runId);
            self::fail('expected the outbox failure');
        } catch (RuntimeException) {
            self::assertSame(RunState::Starting, $fixture->run($runId)->state());
            self::assertCount(2, $fixture->database->outbox);
        }
    }
}
