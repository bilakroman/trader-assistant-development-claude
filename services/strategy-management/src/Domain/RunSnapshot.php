<?php

declare(strict_types=1);

namespace StrategyManagement\Domain;

use DateTimeImmutable;

/** An immutable picture of a run at one state version: what is stored, served and published. */
final readonly class RunSnapshot
{
    public function __construct(
        public RunId $runId,
        public StrategyId $strategyId,
        public Instrument $instrument,
        public Timeframe $timeframe,
        public RunMode $mode,
        public RunState $state,
        public ?StateReason $stateReason,
        public StateVersion $stateVersion,
        public DateTimeImmutable $createdAt,
        public ?DateTimeImmutable $startedAt,
        public ?DateTimeImmutable $stoppedAt,
        public DateTimeImmutable $updatedAt,
    ) {
    }
}
