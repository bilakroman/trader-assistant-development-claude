<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Application;

use LogicException;
use StrategyManagement\Application\ApplyExecutorStatus;
use StrategyManagement\Application\ExpireStartingRuns;
use StrategyManagement\Application\GetLatestRun;
use StrategyManagement\Application\GetRun;
use StrategyManagement\Application\HandleExecutorStarted;
use StrategyManagement\Application\RunDefaults;
use StrategyManagement\Application\RunMessages;
use StrategyManagement\Application\RunOutbox;
use StrategyManagement\Application\StartRun;
use StrategyManagement\Application\StartTimeout;
use StrategyManagement\Application\StopRun;
use StrategyManagement\Domain\Instrument;
use StrategyManagement\Domain\Run;
use StrategyManagement\Domain\RunId;
use StrategyManagement\Domain\StrategyId;
use StrategyManagement\Domain\Timeframe;
use StrategyManagement\Tests\Support\FixedClock;
use StrategyManagement\Tests\Support\InMemoryDatabase;
use StrategyManagement\Tests\Support\InMemoryOutbox;
use StrategyManagement\Tests\Support\InMemoryRunRepository;
use StrategyManagement\Tests\Support\InMemoryTransactions;
use StrategyManagement\Tests\Support\RecordingLogger;
use StrategyManagement\Tests\Support\RecordingMetrics;
use StrategyManagement\Tests\Support\SequentialIds;

/** The use cases of the application layer wired to in-memory ports, shared by their tests. */
final class Fixture
{
    public readonly InMemoryDatabase $database;
    public readonly InMemoryRunRepository $runs;
    public readonly InMemoryOutbox $outbox;
    public readonly FixedClock $clock;
    public readonly RecordingMetrics $metrics;
    public readonly RecordingLogger $logger;
    public readonly StartRun $startRun;
    public readonly StopRun $stopRun;
    public readonly GetRun $getRun;
    public readonly GetLatestRun $getLatestRun;
    public readonly ApplyExecutorStatus $applyStatus;
    public readonly HandleExecutorStarted $handleStarted;
    public readonly ExpireStartingRuns $expire;

    public function __construct(int $startTimeoutSeconds = 60)
    {
        $this->database = new InMemoryDatabase();
        $this->runs = new InMemoryRunRepository($this->database);
        $this->outbox = new InMemoryOutbox($this->database);
        $this->clock = new FixedClock();
        $this->metrics = new RecordingMetrics();
        $this->logger = new RecordingLogger();
        $transactions = new InMemoryTransactions($this->database);
        $ids = new SequentialIds();
        $runOutbox = new RunOutbox($this->outbox, new RunMessages($this->clock, $ids), $this->metrics, $this->logger);
        $defaults = new RunDefaults(StrategyId::fromString('every-fifth-candle'), Timeframe::M5, [Instrument::fromString('EURUSD')]);

        $this->startRun = new StartRun($this->runs, $runOutbox, $transactions, $defaults, $this->clock, $ids, $this->metrics);
        $this->stopRun = new StopRun($this->runs, $runOutbox, $transactions, $this->clock);
        $this->getRun = new GetRun($this->runs);
        $this->getLatestRun = new GetLatestRun($this->runs);
        $this->applyStatus = new ApplyExecutorStatus($this->runs, $runOutbox, $transactions, $this->clock, $this->logger);
        $this->handleStarted = new HandleExecutorStarted($this->runs, $runOutbox, $transactions, $this->clock, $this->logger);
        $this->expire = new ExpireStartingRuns($this->runs, $runOutbox, $transactions, $this->clock, $this->logger, new StartTimeout($startTimeoutSeconds));
    }

    /** Starts a run through the use case and returns its id; the outbox holds its two messages afterwards. */
    public function startedRunId(): string
    {
        return $this->startRun->execute('EURUSD')->runId->toString();
    }

    public function run(string $runId): Run
    {
        return $this->runs->find(RunId::fromString($runId)) ?? throw new LogicException('no such run');
    }
}
