<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use StrategyManagement\Domain\Instrument;
use StrategyManagement\Domain\InvalidRunValue;
use StrategyManagement\Domain\Run;
use StrategyManagement\Domain\RunId;
use StrategyManagement\Domain\RunSnapshot;

/** `POST /api/v1/runs`: creates a run in state starting and records the run.start command with it. */
final readonly class StartRun
{
    public function __construct(
        private RunRepository $runs,
        private RunOutbox $outbox,
        private TransactionManager $transactions,
        private RunDefaults $defaults,
        private Clock $clock,
        private IdGenerator $ids,
        private RunMetrics $metrics,
    ) {
    }

    /**
     * @throws InvalidRunValue     the instrument is malformed
     * @throws UnknownInstrument   market data does not serve the instrument
     * @throws RunAlreadyActive
     * @throws RunStoreUnavailable
     */
    public function execute(string $instrumentCode): RunSnapshot
    {
        $instrument = Instrument::fromString($instrumentCode);
        if (!$this->defaults->serves($instrument)) {
            throw UnknownInstrument::named($instrumentCode);
        }

        $snapshot = $this->transactions->run(function () use ($instrument): RunSnapshot {
            if (null !== $this->runs->findActiveForUpdate()) {
                throw RunAlreadyActive::create();
            }
            $run = Run::requestStart(
                RunId::fromString($this->ids->newId()),
                $this->defaults->strategyId(),
                $instrument,
                $this->defaults->timeframe(),
                $this->defaults->mode(),
                $this->clock->now(),
            );
            $this->runs->add($run);
            $this->outbox->recordStateChanges($run);
            $this->outbox->sendStart($run);

            return $run->snapshot();
        });
        $this->metrics->runStarted();

        return $snapshot;
    }
}
