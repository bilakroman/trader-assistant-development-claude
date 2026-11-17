<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Config;

use RuntimeException;

/** The configuration of the process is missing or invalid; the process must not start. */
final class ConfigurationError extends RuntimeException
{
    public static function because(string $reason): self
    {
        return new self($reason);
    }
}
