<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use RuntimeException;

/** A run is starting, running or stopping; only one may be active. */
final class RunAlreadyActive extends RuntimeException
{
    public static function create(): self
    {
        return new self('a run is already active');
    }
}
