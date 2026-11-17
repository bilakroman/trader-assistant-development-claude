<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

/** Delay before retry number n: doubles from one second up to a ceiling. */
final readonly class RetryBackoff
{
    private const FIRST_DELAY_SECONDS = 1.0;
    private const MAX_DELAY_SECONDS = 15.0;

    /** @param positive-int $attempt the number of the failed attempt, starting at 1 */
    public function delayAfter(int $attempt): float
    {
        return min(self::MAX_DELAY_SECONDS, self::FIRST_DELAY_SECONDS * (2 ** min($attempt - 1, 16)));
    }
}
