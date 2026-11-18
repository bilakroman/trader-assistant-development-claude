<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Application;

use PHPUnit\Framework\TestCase;
use StrategyManagement\Application\ConsumeExecutorStatuses;
use StrategyManagement\Application\ExecutorMessageParser;
use StrategyManagement\Application\MessagingUnavailable;
use StrategyManagement\Application\RetryBackoff;
use StrategyManagement\Domain\RunState;
use StrategyManagement\Domain\StateReason;
use StrategyManagement\Tests\Support\ScriptedStatusQueue;

final class ConsumeExecutorStatusesTest extends TestCase
{
    private const MESSAGE_ID = 'c5a6e3f4-9dab-4b0c-9e2f-3a4b5c6d7e8f';
    private const INSTANCE_ID = 'd6b7f4a5-0ebc-4c1d-8f3a-4b5c6d7e8f90';

    private Fixture $fixture;
    private ScriptedStatusQueue $queue;
    private ConsumeExecutorStatuses $consumer;

    protected function setUp(): void
    {
        $this->fixture = new Fixture();
        $this->queue = new ScriptedStatusQueue();
        $this->consumer = new ConsumeExecutorStatuses(
            $this->queue,
            new ExecutorMessageParser(),
            $this->fixture->applyStatus,
            $this->fixture->handleStarted,
            new RetryBackoff(),
            $this->fixture->clock,
            $this->fixture->logger,
        );
    }

    public function testAnEmptyQueueDoesNoWork(): void
    {
        self::assertFalse($this->consumer->tick());
    }

    public function testAMessageIsAcknowledgedOnlyAfterItsStateChangeIsCommitted(): void
    {
        $runId = $this->fixture->startedRunId();
        $tag = $this->queue->push($this->statusBody($runId, 'running'));

        self::assertTrue($this->consumer->tick());

        self::assertSame(RunState::Running, $this->fixture->run($runId)->state());
        self::assertSame([$tag], $this->queue->acknowledged);
        self::assertSame([], $this->queue->deadLettered);
    }

    public function testEveryReceivedMessageIsLoggedAtInfoLevelWithItsIdAndType(): void
    {
        $runId = $this->fixture->startedRunId();
        $this->queue->push($this->statusBody($runId, 'running'));
        $this->queue->push($this->started());

        $this->consumer->tick();
        $this->consumer->tick();

        $received = array_values(array_filter(
            $this->fixture->logger->recordsAt('info'),
            static fn (array $record): bool => 'executor message received' === $record['message'],
        ));
        self::assertCount(2, $received);
        self::assertSame('run.status', $received[0]['context']['type']);
        self::assertSame('executor.started', $received[1]['context']['type']);
        self::assertSame(['message_id', 'type'], array_keys($received[0]['context']));
    }

    public function testExecutorStartedStopsTheActiveRun(): void
    {
        $runId = $this->fixture->startedRunId();
        $tag = $this->queue->push($this->started());

        $this->consumer->tick();

        $run = $this->fixture->run($runId)->snapshot();
        self::assertSame(RunState::Stopped, $run->state);
        self::assertSame(StateReason::ExecutorRestarted, $run->stateReason);
        self::assertSame([$tag], $this->queue->acknowledged);
    }

    public function testAStatusThatDoesNotFitIsAcknowledgedAndIgnored(): void
    {
        $runId = $this->fixture->startedRunId();
        $this->queue->push($this->statusBody($runId, 'running'));
        $this->queue->push($this->statusBody($runId, 'running'));

        $this->consumer->tick();
        $this->consumer->tick();

        self::assertSame([1, 2], $this->queue->acknowledged);
        self::assertSame(RunState::Running, $this->fixture->run($runId)->state());
    }

    public function testAMalformedMessageIsDeadLetteredAndLoggedWithItsIdAndTheConsumerGoesOn(): void
    {
        $runId = $this->fixture->startedRunId();
        $bad = $this->queue->push('{"message_id":"'.self::MESSAGE_ID.'","type":"run.status"}');
        $good = $this->queue->push($this->statusBody($runId, 'running'));

        $this->consumer->tick();
        $this->consumer->tick();

        self::assertSame([$bad], $this->queue->deadLettered);
        self::assertSame([$good], $this->queue->acknowledged);
        $errors = $this->fixture->logger->recordsAt('error');
        self::assertCount(1, $errors);
        self::assertSame(self::MESSAGE_ID, $errors[0]['context']['message_id']);
        self::assertSame(RunState::Running, $this->fixture->run($runId)->state());
    }

    public function testABodyThatIsNotJsonIsDeadLettered(): void
    {
        $tag = $this->queue->push('garbage');

        $this->consumer->tick();

        self::assertSame([$tag], $this->queue->deadLettered);
        self::assertSame('unknown', $this->fixture->logger->recordsAt('error')[0]['context']['message_id']);
    }

    public function testADatabaseOutageKeepsTheMessageUnacknowledgedAndRetriesAfterAtLeastOneSecond(): void
    {
        $runId = $this->fixture->startedRunId();
        $tag = $this->queue->push($this->statusBody($runId, 'running'));
        $this->fixture->database->unavailable = true;

        $this->consumer->tick();
        self::assertSame([], $this->queue->acknowledged);
        $this->fixture->database->unavailable = false;
        self::assertFalse($this->consumer->tick(), 'the retry waits for its delay');
        self::assertSame([], $this->queue->acknowledged);

        $this->fixture->clock->advanceSeconds(1);
        self::assertTrue($this->consumer->tick());

        self::assertSame([$tag], $this->queue->acknowledged);
        self::assertSame(RunState::Running, $this->fixture->run($runId)->state());
        self::assertSame([], $this->queue->deadLettered);
    }

    public function testAfterFiveFailedAttemptsTheMessageIsDeadLettered(): void
    {
        $runId = $this->fixture->startedRunId();
        $tag = $this->queue->push($this->statusBody($runId, 'running'));
        $this->fixture->database->unavailable = true;

        for ($attempt = 1; $attempt <= ConsumeExecutorStatuses::MAX_ATTEMPTS; ++$attempt) {
            self::assertSame([], $this->queue->deadLettered, 'attempt '.$attempt);
            $this->consumer->tick();
            $this->fixture->clock->advanceSeconds(16);
        }

        self::assertSame([$tag], $this->queue->deadLettered);
        self::assertSame([], $this->queue->acknowledged);
        self::assertNotSame([], $this->fixture->logger->recordsAt('error'));
    }

    public function testTheNextMessageWaitsForTheOneBeingRetried(): void
    {
        $runId = $this->fixture->startedRunId();
        $this->queue->push($this->statusBody($runId, 'running'));
        $second = $this->queue->push($this->statusBody($runId, 'stopped', 'user_request'));
        $this->fixture->database->unavailable = true;
        $this->consumer->tick();
        $this->fixture->database->unavailable = false;

        $this->consumer->tick();
        self::assertSame([], $this->queue->acknowledged, 'order is kept');
        $this->fixture->clock->advanceSeconds(1);
        $this->consumer->tick();
        $this->consumer->tick();

        self::assertSame([1, $second], $this->queue->acknowledged);
        self::assertSame(RunState::Stopped, $this->fixture->run($runId)->state());
    }

    public function testALostAcknowledgementSurfacesAndTheRedeliveryIsHarmless(): void
    {
        $runId = $this->fixture->startedRunId();
        $body = $this->statusBody($runId, 'running');
        $this->queue->push($body);
        $this->queue->failAcknowledgements = true;

        try {
            $this->consumer->tick();
            self::fail('expected MessagingUnavailable');
        } catch (MessagingUnavailable) {
            $this->queue->failAcknowledgements = false;
        }
        self::assertSame(RunState::Running, $this->fixture->run($runId)->state(), 'the change was committed before the acknowledgement');

        $redelivery = $this->queue->push($body);
        $this->consumer->tick();

        self::assertSame([$redelivery], $this->queue->acknowledged);
        self::assertSame(2, $this->fixture->run($runId)->snapshot()->stateVersion->toInt(), 'the duplicate changed nothing');
    }

    public function testALostBrokerConnectionWhileFetchingSurfaces(): void
    {
        $this->queue->unavailable = true;

        $this->expectException(MessagingUnavailable::class);

        $this->consumer->tick();
    }

    public function testAnUnexpectedFailureDeadLettersTheMessageInsteadOfStoppingTheConsumer(): void
    {
        $runId = $this->fixture->startedRunId();
        $tag = $this->queue->push($this->statusBody($runId, 'running'));
        $this->fixture->outbox->failRecordingAfter = 2;

        $this->consumer->tick();

        self::assertSame([$tag], $this->queue->deadLettered);
        self::assertSame(RunState::Starting, $this->fixture->run($runId)->state(), 'the transaction was rolled back');
    }

    private function statusBody(string $runId, string $state, ?string $reason = null): string
    {
        return json_encode(array_filter([
            'message_id' => self::MESSAGE_ID,
            'type' => 'run.status',
            'schema_version' => 1,
            'occurred_at' => '2026-11-13T10:00:01.000Z',
            'producer' => 'strategy-execution',
            'executor_instance_id' => self::INSTANCE_ID,
            'run_id' => $runId,
            'state' => $state,
            'reason' => $reason,
        ]), JSON_THROW_ON_ERROR);
    }

    private function started(): string
    {
        return json_encode([
            'message_id' => self::MESSAGE_ID,
            'type' => 'executor.started',
            'schema_version' => 1,
            'occurred_at' => '2026-11-13T10:00:01.000Z',
            'producer' => 'strategy-execution',
            'executor_instance_id' => self::INSTANCE_ID,
        ], JSON_THROW_ON_ERROR);
    }
}
