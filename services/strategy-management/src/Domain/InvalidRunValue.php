<?php

declare(strict_types=1);

namespace StrategyManagement\Domain;

use InvalidArgumentException;

/** A value of a run (identifier, instrument, strategy) breaks its rules. */
final class InvalidRunValue extends InvalidArgumentException
{
    public static function because(string $reason): self
    {
        return new self($reason);
    }
}
