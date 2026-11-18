<?php

declare(strict_types=1);

namespace StrategyOutcomes\Application;

/** Called regularly by the long-running consumer so that health, metrics and gauges stay current. */
interface Heartbeat
{
    public function beat(): void;
}
