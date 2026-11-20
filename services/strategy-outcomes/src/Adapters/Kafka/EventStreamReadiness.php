<?php

declare(strict_types=1);

namespace StrategyOutcomes\Adapters\Kafka;

use StrategyOutcomes\Application\EventStream;
use StrategyOutcomes\Application\ReadinessCheck;

/** Ready when the consumer is connected: partitions assigned and the broker answers. */
final readonly class EventStreamReadiness implements ReadinessCheck
{
    public function __construct(private EventStream $stream)
    {
    }

    public function name(): string
    {
        return 'kafka';
    }

    public function isReady(): bool
    {
        return $this->stream->isConnected();
    }
}
