<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Application;

use PHPUnit\Framework\TestCase;
use StrategyManagement\Application\InfrastructureUnavailable;
use StrategyManagement\Application\PublishFailed;
use StrategyManagement\Application\RelayOutbox;
use StrategyManagement\Application\RunStoreUnavailable;
use StrategyManagement\Tests\Support\OrderedPublisher;
use StrategyManagement\Tests\Support\PublishLog;
use StrategyManagement\Tests\Support\RecordingPublisher;

final class RelayOutboxTest extends TestCase
{
    private Fixture $fixture;
    private RecordingPublisher $commands;
    private RecordingPublisher $runStates;
    private RelayOutbox $relay;

    protected function setUp(): void
    {
        $this->fixture = new Fixture();
        $this->commands = new RecordingPublisher();
        $this->runStates = new RecordingPublisher();
        $this->relay = new RelayOutbox($this->fixture->outbox, $this->commands, $this->runStates, $this->fixture->metrics, $this->fixture->logger);
    }

    public function testDeliversEveryMessageToItsBrokerAndMarksItSent(): void
    {
        $this->fixture->startedRunId();

        self::assertSame(2, $this->relay->execute());

        self::assertCount(1, $this->commands->confirmed);
        self::assertCount(1, $this->runStates->confirmed);
        self::assertSame(0, $this->fixture->outbox->pendingCount());
        self::assertSame(0, $this->fixture->metrics->pending);
    }

    public function testEveryDeliveredMessageIsLoggedAtInfoLevelWithoutItsPayload(): void
    {
        $this->fixture->startedRunId();
        $before = count($this->fixture->logger->recordsAt('info'));

        $this->relay->execute();

        $delivered = array_slice($this->fixture->logger->recordsAt('info'), $before);
        self::assertCount(2, $delivered);
        foreach ($delivered as $record) {
            self::assertSame('outbox message delivered', $record['message']);
            self::assertSame(['destination', 'message_id'], array_keys($record['context']));
        }
    }

    public function testNothingPendingDeliversNothing(): void
    {
        self::assertSame(0, $this->relay->execute());
        self::assertNull($this->fixture->metrics->pending);
    }

    public function testMessagesAreDeliveredInCommitOrderAcrossBothBrokers(): void
    {
        $log = new PublishLog();
        $runId = $this->fixture->startedRunId();
        $this->fixture->stopRun->execute($runId);

        (new RelayOutbox($this->fixture->outbox, new OrderedPublisher('command', $log), new OrderedPublisher('state', $log), $this->fixture->metrics, $this->fixture->logger))->execute();

        // start: state, command; stop: state, command (RunOutbox records the state change first).
        self::assertSame(['state', 'command', 'state', 'command'], $log->entries());
    }

    public function testAMessageIsNotMarkedSentWithoutTheBrokersConfirmation(): void
    {
        $this->fixture->startedRunId();
        $this->commands->refuse = true;
        $this->runStates->refuse = true;

        try {
            $this->relay->execute();
            self::fail('expected the failure to surface');
        } catch (PublishFailed) {
            self::assertSame(2, $this->fixture->outbox->pendingCount());
        }
    }

    public function testAMessageThatIsNotConfirmedBlocksTheOnesBehindIt(): void
    {
        $runId = $this->fixture->startedRunId();
        $this->fixture->stopRun->execute($runId);
        $this->commands->refuse = true;

        try {
            $this->relay->execute();
        } catch (InfrastructureUnavailable) {
        }

        // The first message is a run state (confirmed); the command behind it is refused; the later state change
        // of the stop request must not overtake the command.
        self::assertCount(1, $this->runStates->confirmed);
        self::assertSame(3, $this->fixture->outbox->pendingCount());
    }

    public function testDeliveryContinuesWhereItStoppedOnceTheBrokerIsBack(): void
    {
        $this->fixture->startedRunId();
        $this->commands->refuse = true;
        try {
            $this->relay->execute();
        } catch (PublishFailed) {
        }
        $this->commands->refuse = false;

        self::assertSame(1, $this->relay->execute());

        self::assertSame(0, $this->fixture->outbox->pendingCount());
        self::assertCount(1, $this->commands->confirmed);
        self::assertCount(1, $this->runStates->confirmed, 'the confirmed state message is not sent twice');
    }

    public function testADatabaseOutageSurfaces(): void
    {
        $this->fixture->startedRunId();
        $this->fixture->database->unavailable = true;

        $this->expectException(RunStoreUnavailable::class);

        $this->relay->execute();
    }

    public function testReportPendingPublishesTheGauge(): void
    {
        $this->fixture->startedRunId();

        $this->relay->reportPending();

        self::assertSame(2, $this->fixture->metrics->pending);
    }
}
