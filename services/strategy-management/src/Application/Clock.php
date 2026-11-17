<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use DateTimeImmutable;

/** Source of the current time, injected so that time is never read directly. */
interface Clock
{
    public function now(): DateTimeImmutable;
}
