<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Support;

use StrategyOutcomes\Application\ConsumerMetrics;

/** Test double of the consumer metrics port. */
final class RecordingMetrics implements ConsumerMetrics
{
    public int $stored = 0;
    public int $duplicates = 0;
    public ?int $lag = null;

    public function eventStored(): void
    {
        ++$this->stored;
    }

    public function eventDuplicate(): void
    {
        ++$this->duplicates;
    }

    public function consumerLag(int $messages): void
    {
        $this->lag = $messages;
    }
}
