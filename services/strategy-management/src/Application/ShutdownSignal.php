<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

/** Tells a long-running loop that the process was asked to stop. */
interface ShutdownSignal
{
    public function isRequested(): bool;
}
