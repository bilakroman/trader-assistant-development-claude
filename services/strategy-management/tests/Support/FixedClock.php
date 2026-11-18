<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Support;

use DateTimeImmutable;
use StrategyManagement\Application\Clock;

/** Test double of the clock port: time stands still until advanced. */
class FixedClock implements Clock
{
    public function __construct(private DateTimeImmutable $now = new DateTimeImmutable('2026-11-13T10:00:00Z'))
    {
    }

    public function now(): DateTimeImmutable
    {
        return $this->now;
    }

    public function advanceSeconds(int $seconds): void
    {
        $this->now = $this->now->modify(sprintf('+%d seconds', $seconds));
    }
}
