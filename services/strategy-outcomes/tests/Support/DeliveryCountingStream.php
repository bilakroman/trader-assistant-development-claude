<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Support;

use StrategyOutcomes\Application\EventStream;
use StrategyOutcomes\Application\StreamMessage;

/** Decorates a stream and counts the deliveries whose payload mentions a run id (the topic is shared with other runs). */
final class DeliveryCountingStream implements EventStream
{
    private int $deliveries = 0;

    public function __construct(private readonly EventStream $inner, private readonly string $runId)
    {
    }

    public function deliveries(): int
    {
        return $this->deliveries;
    }

    public function next(int $timeoutMs): ?StreamMessage
    {
        $message = $this->inner->next($timeoutMs);
        if (null !== $message && str_contains((string) $message->payload(), $this->runId)) {
            ++$this->deliveries;
        }

        return $message;
    }

    public function commit(StreamMessage $message): void
    {
        $this->inner->commit($message);
    }

    public function isConnected(): bool
    {
        return $this->inner->isConnected();
    }

    public function lag(): ?int
    {
        return $this->inner->lag();
    }

    public function close(): void
    {
        $this->inner->close();
    }
}
