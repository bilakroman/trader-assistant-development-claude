<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

/** One message taken from the status queue and not yet acknowledged. */
final readonly class StatusDelivery
{
    public function __construct(private int $tag, private string $body)
    {
    }

    public function tag(): int
    {
        return $this->tag;
    }

    public function body(): string
    {
        return $this->body;
    }
}
