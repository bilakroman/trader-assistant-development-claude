<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

/** A message waiting for delivery: the exact JSON body of its contract schema and the key to route it by. */
final readonly class OutgoingMessage
{
    public function __construct(
        private OutgoingDestination $destination,
        private string $key,
        private string $messageId,
        private string $body,
    ) {
    }

    public function destination(): OutgoingDestination
    {
        return $this->destination;
    }

    public function key(): string
    {
        return $this->key;
    }

    public function messageId(): string
    {
        return $this->messageId;
    }

    public function body(): string
    {
        return $this->body;
    }
}
