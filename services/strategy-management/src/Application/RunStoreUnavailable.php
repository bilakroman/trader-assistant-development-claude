<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use Throwable;

/** The database did not answer. */
final class RunStoreUnavailable extends InfrastructureUnavailable
{
    public static function because(string $reason, ?Throwable $previous = null): self
    {
        return new self('the run store is unavailable: '.$reason, 0, $previous);
    }
}
