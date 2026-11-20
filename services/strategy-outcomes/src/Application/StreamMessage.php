<?php

declare(strict_types=1);

namespace StrategyOutcomes\Application;

/** A message read from the event stream, with the position needed to commit it. */
final readonly class StreamMessage
{
    public function __construct(
        private string $topic,
        private int $partition,
        private int $offset,
        private ?string $payload,
    ) {
    }

    public function topic(): string
    {
        return $this->topic;
    }

    public function partition(): int
    {
        return $this->partition;
    }

    public function offset(): int
    {
        return $this->offset;
    }

    /** The message value; null for a message without a value. */
    public function payload(): ?string
    {
        return $this->payload;
    }
}
