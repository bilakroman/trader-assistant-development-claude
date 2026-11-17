<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Support;

use StrategyManagement\Application\ShutdownSignal;

/** Test double of the shutdown port. */
final class SwitchableShutdown implements ShutdownSignal
{
    private bool $requested = false;

    public function request(): void
    {
        $this->requested = true;
    }

    public function isRequested(): bool
    {
        return $this->requested;
    }
}
