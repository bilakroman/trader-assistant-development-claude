<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Support;

use StrategyOutcomes\Application\Pauser;

/** Test double of the pauser port: records the delays and never waits. */
final class RecordingPauser implements Pauser
{
    /** @var list<float> */
    public array $delays = [];
    private ?SwitchableShutdown $shutdown = null;
    private int $pausesBeforeShutdown = 0;

    public function requestShutdownAfter(SwitchableShutdown $shutdown, int $pauses): void
    {
        $this->shutdown = $shutdown;
        $this->pausesBeforeShutdown = $pauses;
    }

    public function pause(float $seconds): void
    {
        $this->delays[] = $seconds;
        if (null !== $this->shutdown && count($this->delays) >= $this->pausesBeforeShutdown) {
            $this->shutdown->request();
        }
    }
}
