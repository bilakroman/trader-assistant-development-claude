<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Entrypoints;

use PHPUnit\Framework\TestCase;
use Prometheus\CollectorRegistry;
use Prometheus\Storage\InMemory;
use StrategyManagement\Adapters\Metrics\PrometheusMetrics;
use StrategyManagement\Adapters\Metrics\RuntimeMetrics;
use StrategyManagement\Application\ConsumeExecutorStatuses;
use StrategyManagement\Application\ExecutorMessageParser;
use StrategyManagement\Application\RelayOutbox;
use StrategyManagement\Application\RetryBackoff;
use StrategyManagement\Domain\RunState;
use StrategyManagement\Entrypoints\OperationalEndpoints;
use StrategyManagement\Entrypoints\Worker\WorkerHttpServer;
use StrategyManagement\Entrypoints\Worker\WorkerLoop;
use StrategyManagement\Tests\Support\RecordingPublisher;
use StrategyManagement\Tests\Support\ScriptedStatusQueue;
use StrategyManagement\Tests\Support\StubReadiness;
use StrategyManagement\Tests\Support\SwitchableShutdown;
use StrategyManagement\Tests\Unit\Application\Fixture;

/** One iteration of the worker: relay, statuses and the start timeout, with a dependency down or up. */
final class WorkerLoopTest extends TestCase
{
    private Fixture $fixture;
    private RecordingPublisher $commands;
    private RecordingPublisher $runStates;
    private ScriptedStatusQueue $queue;
    private WorkerHttpServer $server;
    private SwitchableShutdown $shutdown;
    private WorkerLoop $loop;

    protected function setUp(): void
    {
        $this->fixture = new Fixture(60);
        $this->commands = new RecordingPublisher();
        $this->runStates = new RecordingPublisher();
        $this->queue = new ScriptedStatusQueue();
        $this->shutdown = new SwitchableShutdown();
        $metrics = new PrometheusMetrics(new CollectorRegistry(new InMemory(), false), new RuntimeMetrics());
        $this->server = new WorkerHttpServer('tcp://127.0.0.1:0', new OperationalEndpoints([new StubReadiness('database', true)], $metrics), $metrics, $this->fixture->clock, $this->fixture->logger);
        $this->server->listen();
        $backoff = new RetryBackoff();
        $this->loop = new WorkerLoop(
            new RelayOutbox($this->fixture->outbox, $this->commands, $this->runStates, $this->fixture->metrics, $this->fixture->logger),
            new ConsumeExecutorStatuses($this->queue, new ExecutorMessageParser(), $this->fixture->applyStatus, $this->fixture->handleStarted, $backoff, $this->fixture->clock, $this->fixture->logger),
            $this->fixture->expire,
            $this->server,
            $this->shutdown,
            $this->fixture->clock,
            $backoff,
            $this->fixture->logger,
        );
    }

    protected function tearDown(): void
    {
        $this->server->close();
    }

    public function testRelaysTheOutboxAndAnswersTheStatusInOneIteration(): void
    {
        $runId = $this->fixture->startedRunId();
        $this->queue->push($this->runningStatus($runId));

        $this->loop->iterate();

        self::assertCount(1, $this->commands->confirmed);
        self::assertSame(RunState::Running, $this->fixture->run($runId)->state());
        self::assertSame([1], $this->queue->acknowledged);
    }

    public function testFailsAStartingRunAfterTheTimeoutAndRelaysTheStopCommand(): void
    {
        $runId = $this->fixture->startedRunId();
        $this->loop->iterate();
        $this->fixture->clock->advanceSeconds(61);

        $this->loop->iterate();
        $this->loop->iterate();

        self::assertSame(RunState::Failed, $this->fixture->run($runId)->state());
        self::assertCount(2, $this->commands->confirmed, 'run.start, then run.stop after the timeout');
        self::assertSame(0, $this->fixture->outbox->pendingCount());
    }

    public function testABrokerOutageLeavesTheCommandInTheOutboxAndItIsDeliveredAfterwards(): void
    {
        $runId = $this->fixture->startedRunId();
        $this->commands->refuse = true;
        $this->shutdown->requestAfter(1);

        $this->loop->iterate();
        $this->shutdown->clear();

        self::assertSame(RunState::Starting, $this->fixture->run($runId)->state());
        self::assertGreaterThan(0, $this->fixture->outbox->pendingCount());
        self::assertNotSame([], $this->fixture->logger->recordsAt('warning'));

        $this->commands->refuse = false;
        $this->fixture->clock->advanceSeconds(20);
        $this->loop->iterate();

        self::assertCount(1, $this->commands->confirmed);
        self::assertSame(0, $this->fixture->outbox->pendingCount());
    }

    public function testADatabaseOutageDoesNotStopTheWorker(): void
    {
        $this->fixture->startedRunId();
        $this->fixture->database->unavailable = true;
        $this->shutdown->requestAfter(1);

        $this->loop->iterate();
        $this->shutdown->clear();
        $this->fixture->database->unavailable = false;
        $this->fixture->clock->advanceSeconds(20);
        $this->loop->iterate();

        self::assertSame(0, $this->fixture->outbox->pendingCount());
    }

    public function testRunStopsWhenShutdownIsRequested(): void
    {
        $this->shutdown->request();

        $this->loop->run();

        $this->addToAssertionCount(1);
    }

    private function runningStatus(string $runId): string
    {
        return json_encode([
            'message_id' => 'c5a6e3f4-9dab-4b0c-9e2f-3a4b5c6d7e8f',
            'type' => 'run.status',
            'schema_version' => 1,
            'occurred_at' => '2026-11-13T10:00:01.000Z',
            'producer' => 'strategy-execution',
            'executor_instance_id' => 'd6b7f4a5-0ebc-4c1d-8f3a-4b5c6d7e8f90',
            'run_id' => $runId,
            'state' => 'running',
        ], JSON_THROW_ON_ERROR);
    }
}
