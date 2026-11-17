<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use RuntimeException;

/** Market data does not serve the instrument, so no run may be started on it. */
final class UnknownInstrument extends RuntimeException
{
    public static function named(string $instrument): self
    {
        return new self(sprintf('instrument %s is not served', $instrument));
    }
}
