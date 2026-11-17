<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Support;

use StrategyManagement\Application\RunMetrics;
use StrategyManagement\Domain\RunState;

/** Test double of the metrics port. */
final class RecordingMetrics implements RunMetrics
{
    public int $started = 0;
    /** @var list<string> */
    public array $stateChanges = [];
    public ?int $pending = null;

    public function runStarted(): void
    {
        ++$this->started;
    }

    public function stateChanged(RunState $state): void
    {
        $this->stateChanges[] = $state->value;
    }

    public function outboxPending(int $messages): void
    {
        $this->pending = $messages;
    }
}
