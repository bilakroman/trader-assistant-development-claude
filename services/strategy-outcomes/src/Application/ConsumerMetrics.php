<?php

declare(strict_types=1);

namespace StrategyOutcomes\Application;

/** Counters and gauges of the consumer. */
interface ConsumerMetrics
{
    public function eventStored(): void;

    public function eventDuplicate(): void;

    public function consumerLag(int $messages): void;
}
