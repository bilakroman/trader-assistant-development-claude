<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Unit\Application;

use DateTimeImmutable;
use PHPUnit\Framework\TestCase;
use RuntimeException;
use StrategyOutcomes\Application\ConsumeStrategyEvents;
use StrategyOutcomes\Application\EventNotStorable;
use StrategyOutcomes\Application\EventRepository;
use StrategyOutcomes\Application\RetryBackoff;
use StrategyOutcomes\Application\StoreEvent;
use StrategyOutcomes\Application\StoreOutcome;
use StrategyOutcomes\Application\StrategyEventMessageParser;
use StrategyOutcomes\Domain\RunId;
use StrategyOutcomes\Domain\StrategyEvent;
use StrategyOutcomes\Tests\Support\CountingHeartbeat;
use StrategyOutcomes\Tests\Support\EventFactory;
use StrategyOutcomes\Tests\Support\FixedClock;
use StrategyOutcomes\Tests\Support\InMemoryEventRepository;
use StrategyOutcomes\Tests\Support\RecordingLogger;
use StrategyOutcomes\Tests\Support\RecordingMetrics;
use StrategyOutcomes\Tests\Support\RecordingPauser;
use StrategyOutcomes\Tests\Support\ScriptedEventStream;
use StrategyOutcomes\Tests\Support\SwitchableShutdown;

final class ConsumeStrategyEventsTest extends TestCase
{
    private SwitchableShutdown $shutdown;
    private ScriptedEventStream $stream;
    private InMemoryEventRepository $repository;
    private RecordingMetrics $metrics;
    private RecordingPauser $pauser;
    private CountingHeartbeat $heartbeat;
    private RecordingLogger $logger;

    protected function setUp(): void
    {
        $this->shutdown = new SwitchableShutdown();
        $this->stream = new ScriptedEventStream($this->shutdown);
        $this->repository = new InMemoryEventRepository();
        $this->metrics = new RecordingMetrics();
        $this->pauser = new RecordingPauser();
        $this->heartbeat = new CountingHeartbeat();
        $this->logger = new RecordingLogger();
    }

    public function testEventsAreStoredAndTheirOffsetsCommitted(): void
    {
        $this->stream->publish(EventFactory::messageJson(1));
        $this->stream->publish(EventFactory::messageJson(2));

        $this->consumer($this->repository)->run();

        self::assertSame(2, $this->repository->count());
        self::assertSame([0, 1], $this->stream->committedOffsets());
        self::assertSame(2, $this->metrics->stored);
    }

    public function testEveryStoredEventIsLoggedAtInfoLevelWithItsIdentityOnly(): void
    {
        $this->stream->publish(EventFactory::messageJson(1));

        $this->consumer($this->repository)->run();

        $info = $this->logger->recordsAt('info');
        self::assertCount(1, $info);
        self::assertSame('strategy event stored', $info[0]['message']);
        self::assertSame(['event_id', 'run_id', 'sequence', 'event_type'], array_keys($info[0]['context']));
        self::assertSame(1, $info[0]['context']['sequence']);
    }

    public function testARedeliveredEventIsLoggedAtInfoLevelAsAlreadyStored(): void
    {
        $this->stream->publish(EventFactory::messageJson(1));
        $this->stream->publish(EventFactory::messageJson(1));

        $this->consumer($this->repository)->run();

        $messages = array_column($this->logger->recordsAt('info'), 'message');
        self::assertSame(['strategy event stored', 'strategy event already stored, delivery ignored'], $messages);
    }

    public function testRedeliveredEventIsStoredOnceAndStillCommitted(): void
    {
        $this->stream->publish(EventFactory::messageJson(1));
        $this->stream->publish(EventFactory::messageJson(1));

        $this->consumer($this->repository)->run();

        self::assertSame(1, $this->repository->count());
        self::assertSame([0, 1], $this->stream->committedOffsets());
        self::assertSame(1, $this->metrics->duplicates);
    }

    public function testInvalidMessagesAreLoggedWithTheirPositionAndSkipped(): void
    {
        $this->stream->publish('{not json');
        $this->stream->publish(null);
        $this->stream->publish(EventFactory::messageJson(1));

        $this->consumer($this->repository)->run();

        self::assertSame(1, $this->repository->count());
        self::assertSame([0, 1, 2], $this->stream->committedOffsets());
        $errors = $this->logger->recordsAt('error');
        self::assertCount(2, $errors);
        self::assertSame(['topic' => 'strategy.events.v1', 'partition' => 0, 'offset' => 0], array_intersect_key($errors[0]['context'], ['topic' => 1, 'partition' => 1, 'offset' => 1]));
        self::assertStringNotContainsString('not json', (string) json_encode($errors));
    }

    public function testADatabaseOutagePausesConsumptionAndTheSameMessageIsRetriedUntilStored(): void
    {
        $this->repository->failNextStores(3);
        $this->stream->publish(EventFactory::messageJson(1));
        $this->stream->publish(EventFactory::messageJson(2));

        $this->consumer($this->repository)->run();

        self::assertSame([1.0, 2.0, 4.0], $this->pauser->delays);
        self::assertSame(2, $this->repository->count());
        self::assertSame([0, 1], $this->stream->committedOffsets());
        self::assertCount(3, $this->logger->recordsAt('warning'));
    }

    public function testNothingIsCommittedWhileTheStoreIsDown(): void
    {
        $this->repository->failNextStores(1000);
        $this->stream->publish(EventFactory::messageJson(1));
        $this->pauser->requestShutdownAfter($this->shutdown, 2);

        $this->consumer($this->repository)->run();

        self::assertSame([], $this->stream->committedOffsets());
        self::assertSame(0, $this->repository->count());
    }

    public function testAnEventTheStoreRejectsForGoodIsSkippedAndTheNextOneIsProcessed(): void
    {
        $repository = new class implements EventRepository {
            public function store(StrategyEvent $event, DateTimeImmutable $storedAt): StoreOutcome
            {
                if (1 === $event->sequence()->toInt()) {
                    throw EventNotStorable::causedBy(new RuntimeException('unsupported Unicode escape'));
                }

                return StoreOutcome::Stored;
            }

            public function findAfter(RunId $runId, int $afterSequence, int $limit): array
            {
                return [];
            }
        };
        $this->stream->publish(EventFactory::messageJson(1));
        $this->stream->publish(EventFactory::messageJson(2));

        $this->consumer($repository)->run();

        self::assertSame([0, 1], $this->stream->committedOffsets());
        self::assertSame(1, $this->metrics->stored);
        self::assertCount(1, $this->logger->recordsAt('error'));
    }

    public function testAFailedCommitIsLoggedAndConsumptionContinues(): void
    {
        $this->stream->failCommits();
        $this->stream->publish(EventFactory::messageJson(1));
        $this->stream->publish(EventFactory::messageJson(2));

        $this->consumer($this->repository)->run();

        self::assertSame(2, $this->repository->count());
        self::assertCount(2, $this->logger->recordsAt('warning'));
    }

    public function testTheHeartbeatBeatsOncePerIteration(): void
    {
        $this->stream->publish(EventFactory::messageJson(1));

        $this->consumer($this->repository)->run();

        self::assertSame(2, $this->heartbeat->beats);
    }

    public function testNothingIsReadOnceShutdownWasRequested(): void
    {
        $this->stream->publish(EventFactory::messageJson(1));
        $this->shutdown->request();

        $this->consumer($this->repository)->run();

        self::assertSame(0, $this->repository->count());
    }

    private function consumer(EventRepository $repository): ConsumeStrategyEvents
    {
        return new ConsumeStrategyEvents(
            $this->stream,
            new StrategyEventMessageParser(),
            new StoreEvent($repository, new FixedClock()),
            new RetryBackoff(),
            $this->metrics,
            $this->heartbeat,
            $this->pauser,
            $this->shutdown,
            $this->logger,
        );
    }
}
