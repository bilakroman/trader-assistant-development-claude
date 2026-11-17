<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Support;

use StrategyOutcomes\Application\Heartbeat;

/** Test double of the heartbeat port. */
final class CountingHeartbeat implements Heartbeat
{
    public int $beats = 0;

    public function beat(): void
    {
        ++$this->beats;
    }
}
