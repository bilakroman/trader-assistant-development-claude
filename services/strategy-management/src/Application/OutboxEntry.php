<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

/** A stored outgoing message with its position in commit order. */
final readonly class OutboxEntry
{
    public function __construct(private int $sequence, private OutgoingMessage $message)
    {
    }

    public function sequence(): int
    {
        return $this->sequence;
    }

    public function message(): OutgoingMessage
    {
        return $this->message;
    }
}
