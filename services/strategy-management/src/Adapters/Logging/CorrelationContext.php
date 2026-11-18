<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Logging;

/** The correlation id of the request being handled; one instance per process, set by the HTTP entrypoint. */
final class CorrelationContext
{
    private ?string $correlationId = null;

    public function begin(string $correlationId): void
    {
        $this->correlationId = $correlationId;
    }

    public function end(): void
    {
        $this->correlationId = null;
    }

    public function current(): ?string
    {
        return $this->correlationId;
    }
}
