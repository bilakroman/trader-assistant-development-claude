<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Kafka;

/** What the producer's delivery callback learned about the message in flight. */
final class DeliveryReport
{
    private bool $arrived = false;
    private ?string $failure = null;

    public function expectNext(): void
    {
        $this->arrived = false;
        $this->failure = null;
    }

    public function record(?string $failure): void
    {
        $this->arrived = true;
        $this->failure = $failure;
    }

    public function hasArrived(): bool
    {
        return $this->arrived;
    }

    public function failure(): ?string
    {
        return $this->failure;
    }
}
