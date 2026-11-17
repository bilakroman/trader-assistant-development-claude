<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Support;

use Closure;
use StrategyOutcomes\Application\Heartbeat;

/** Heartbeat of the integration tests: asks the consume loop to stop once a condition holds or a deadline passes. */
final class StopWhen implements Heartbeat
{
    private readonly float $deadline;
    public bool $timedOut = false;

    /** @param Closure(): bool $condition */
    public function __construct(private readonly Closure $condition, private readonly SwitchableShutdown $shutdown, float $timeoutSeconds)
    {
        $this->deadline = microtime(true) + $timeoutSeconds;
    }

    public function beat(): void
    {
        if (($this->condition)()) {
            $this->shutdown->request();
        } elseif (microtime(true) > $this->deadline) {
            $this->timedOut = true;
            $this->shutdown->request();
        }
    }
}
