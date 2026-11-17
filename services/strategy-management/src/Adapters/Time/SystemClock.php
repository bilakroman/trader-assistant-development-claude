<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Time;

use DateTimeImmutable;
use DateTimeZone;
use StrategyManagement\Application\Clock;

/** The wall clock, in UTC, cut to milliseconds so that stored and published instants are identical. */
final class SystemClock implements Clock
{
    public function now(): DateTimeImmutable
    {
        $now = new DateTimeImmutable('now', new DateTimeZone('UTC'));

        return $now->setTime((int) $now->format('H'), (int) $now->format('i'), (int) $now->format('s'), intdiv((int) $now->format('u'), 1000) * 1000);
    }
}
