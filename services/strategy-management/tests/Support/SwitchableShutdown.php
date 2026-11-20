<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Support;

use StrategyManagement\Application\ShutdownSignal;

/** Test double of the shutdown port. */
final class SwitchableShutdown implements ShutdownSignal
{
    private bool $requested = false;
    private ?int $checksLeft = null;

    public function request(): void
    {
        $this->requested = true;
    }

    /** Reports a request once it was asked this many times: lets a test cut a wait that a frozen clock would never end. */
    public function requestAfter(int $checks): void
    {
        $this->checksLeft = $checks;
    }

    public function clear(): void
    {
        $this->requested = false;
        $this->checksLeft = null;
    }

    public function isRequested(): bool
    {
        if (null !== $this->checksLeft && 0 === $this->checksLeft--) {
            $this->requested = true;
        }

        return $this->requested;
    }
}
