<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Support;

use StrategyManagement\Application\ReadinessCheck;

/** Test double of a readiness check. */
final readonly class StubReadiness implements ReadinessCheck
{
    public function __construct(private string $name, private bool $ready)
    {
    }

    public function name(): string
    {
        return $this->name;
    }

    public function isReady(): bool
    {
        return $this->ready;
    }
}
