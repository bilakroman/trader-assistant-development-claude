<?php

declare(strict_types=1);

namespace StrategyOutcomes\Application;

use DateTimeImmutable;

/** Source of the current time, injected so that time is never read directly. */
interface Clock
{
    public function now(): DateTimeImmutable;
}
