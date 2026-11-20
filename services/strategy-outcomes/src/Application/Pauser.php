<?php

declare(strict_types=1);

namespace StrategyOutcomes\Application;

/** Waits without blocking the rest of the process (health and metrics are still answered). */
interface Pauser
{
    public function pause(float $seconds): void;
}
