<?php

declare(strict_types=1);

namespace StrategyOutcomes\Entrypoints\Worker;

use StrategyOutcomes\Application\Clock;
use StrategyOutcomes\Application\Pauser;
use StrategyOutcomes\Application\ShutdownSignal;

/** Waits by serving health and metrics requests, so the container stays observable while consumption is paused. */
final readonly class ServingPauser implements Pauser
{
    private const SLICE_SECONDS = 0.2;

    public function __construct(private WorkerHttpServer $server, private Clock $clock, private ShutdownSignal $shutdown)
    {
    }

    public function pause(float $seconds): void
    {
        $deadline = $this->seconds() + $seconds;
        while (!$this->shutdown->isRequested() && ($remaining = $deadline - $this->seconds()) > 0.0) {
            $this->server->serve(min(self::SLICE_SECONDS, $remaining));
        }
    }

    private function seconds(): float
    {
        return (float) $this->clock->now()->format('U.u');
    }
}
