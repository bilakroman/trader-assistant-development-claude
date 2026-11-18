<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Application;

use PHPUnit\Framework\TestCase;
use RuntimeException;
use StrategyManagement\Application\RunAlreadyActive;
use StrategyManagement\Application\RunStoreUnavailable;
use StrategyManagement\Application\UnknownInstrument;
use StrategyManagement\Domain\InvalidRunValue;
use StrategyManagement\Domain\RunState;

final class StartRunTest extends TestCase
{
    public function testCreatesAStartingRunOnTheDefaultStrategyAndTimeframe(): void
    {
        $fixture = new Fixture();

        $run = $fixture->startRun->execute('EURUSD');

        self::assertSame(RunState::Starting, $run->state);
        self::assertSame('every-fifth-candle', $run->strategyId->toString());
        self::assertSame('M5', $run->timeframe->value);
        self::assertSame('live', $run->mode->value);
        self::assertSame('EURUSD', $run->instrument->toString());
        self::assertSame(1, $run->stateVersion->toInt());
    }

    public function testRecordsTheStateChangeAndTheStartCommandTogether(): void
    {
        $fixture = new Fixture();

        $runId = $fixture->startedRunId();

        self::assertSame(['starting 1'], $fixture->outbox->stateChanges());
        self::assertSame(['run.start '.$runId], $fixture->outbox->commandTypes());
    }

    public function testLogsTheStateChangeAtInfoLevelWithoutPayload(): void
    {
        $fixture = new Fixture();

        $runId = $fixture->startedRunId();

        $info = $fixture->logger->recordsAt('info');
        self::assertCount(1, $info);
        self::assertSame('run state changed', $info[0]['message']);
        self::assertSame(['run_id' => $runId, 'state' => 'starting', 'previous_state' => null, 'state_version' => 1], $info[0]['context']);
    }

    public function testASecondStartWhileARunIsActiveIsAConflict(): void
    {
        $fixture = new Fixture();
        $fixture->startRun->execute('EURUSD');

        $this->expectException(RunAlreadyActive::class);

        $fixture->startRun->execute('EURUSD');
    }

    public function testAConflictRecordsNothingMore(): void
    {
        $fixture = new Fixture();
        $fixture->startRun->execute('EURUSD');

        try {
            $fixture->startRun->execute('EURUSD');
        } catch (RunAlreadyActive) {
        }

        self::assertCount(1, $fixture->database->runs);
        self::assertCount(2, $fixture->database->outbox);
        self::assertSame(1, $fixture->metrics->started);
    }

    public function testAStartIsPossibleAgainOnceTheRunIsTerminal(): void
    {
        $fixture = new Fixture();
        $first = $fixture->startedRunId();
        $fixture->stopRun->execute($first);
        $run = $fixture->run($first);
        $run->markStopped(null, $fixture->clock->now());
        $fixture->runs->save($run);

        $second = $fixture->startRun->execute('EURUSD');

        self::assertNotSame($first, $second->runId->toString());
    }

    public function testAnInstrumentThatIsNotServedIsRefused(): void
    {
        $fixture = new Fixture();

        try {
            $fixture->startRun->execute('GBPUSD');
            self::fail('expected UnknownInstrument');
        } catch (UnknownInstrument) {
            self::assertSame([], $fixture->database->runs);
            self::assertSame([], $fixture->database->outbox);
        }
    }

    public function testAMalformedInstrumentIsRefused(): void
    {
        $this->expectException(InvalidRunValue::class);

        (new Fixture())->startRun->execute('eurusd');
    }

    public function testAFailedOutboxWriteRollsTheRunBack(): void
    {
        $fixture = new Fixture();
        $fixture->outbox->failRecordingAfter = 1;

        try {
            $fixture->startRun->execute('EURUSD');
            self::fail('expected the outbox failure');
        } catch (RuntimeException) {
            self::assertSame([], $fixture->database->runs, 'no run without its command');
            self::assertSame([], $fixture->database->outbox);
            self::assertSame(0, $fixture->metrics->started);
        }
    }

    public function testADatabaseOutagePropagates(): void
    {
        $fixture = new Fixture();
        $fixture->database->unavailable = true;

        $this->expectException(RunStoreUnavailable::class);

        $fixture->startRun->execute('EURUSD');
    }

    public function testCountsTheStartAndTheStateChange(): void
    {
        $fixture = new Fixture();

        $fixture->startRun->execute('EURUSD');

        self::assertSame(1, $fixture->metrics->started);
        self::assertSame(['starting'], $fixture->metrics->stateChanges);
    }
}
