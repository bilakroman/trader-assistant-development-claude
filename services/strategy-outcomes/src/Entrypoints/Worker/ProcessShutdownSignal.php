<?php

declare(strict_types=1);

namespace StrategyOutcomes\Entrypoints\Worker;

use StrategyOutcomes\Application\ShutdownSignal;

/** Set when the process receives SIGTERM or SIGINT (the console command forwards the signal). */
final class ProcessShutdownSignal implements ShutdownSignal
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
