<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use DateTimeImmutable;
use InvalidArgumentException;

/** How long a run may stay `starting` before the executor's confirmation is given up on. */
final readonly class StartTimeout
{
    public function __construct(private int $seconds)
    {
        if ($seconds < 1) {
            throw new InvalidArgumentException('the start timeout must be at least one second');
        }
    }

    public function seconds(): int
    {
        return $this->seconds;
    }

    /** The latest creation time of a run whose start has timed out at `$now`. */
    public function cutoffAt(DateTimeImmutable $now): DateTimeImmutable
    {
        return $now->modify(sprintf('-%d seconds', $this->seconds));
    }
}
