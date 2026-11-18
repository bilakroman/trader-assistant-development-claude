<?php

declare(strict_types=1);

namespace StrategyOutcomes\Adapters\Time;

use DateTimeImmutable;
use DateTimeZone;
use StrategyOutcomes\Application\Clock;

/** The wall clock, in UTC. */
final class SystemClock implements Clock
{
    public function now(): DateTimeImmutable
    {
        return new DateTimeImmutable('now', new DateTimeZone('UTC'));
    }
}
