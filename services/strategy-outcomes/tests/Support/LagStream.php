<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Support;

use StrategyOutcomes\Application\EventStream;
use StrategyOutcomes\Application\StreamMessage;

/** Test double of the stream port that reports a fixed lag and counts how often it was asked. */
final class LagStream implements EventStream
{
    public int $lagReads = 0;

    public function __construct(private readonly int $lag)
    {
    }

    public function next(int $timeoutMs): ?StreamMessage
    {
        return null;
    }

    public function commit(StreamMessage $message): void
    {
    }

    public function isConnected(): bool
    {
        return true;
    }

    public function lag(): ?int
    {
        ++$this->lagReads;

        return $this->lag > 0 ? $this->lag : null;
    }

    public function close(): void
    {
    }
}
