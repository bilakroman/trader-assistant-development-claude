<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use StrategyManagement\Domain\RunState;

/** Counters and gauges of the run life cycle. */
interface RunMetrics
{
    public function runStarted(): void;

    public function stateChanged(RunState $state): void;

    public function outboxPending(int $messages): void;
}
