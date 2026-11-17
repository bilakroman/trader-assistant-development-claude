<?php

declare(strict_types=1);

namespace StrategyOutcomes\Application;

use InvalidArgumentException;

/** The request for a page of events is out of range or malformed. */
final class InvalidPageRequest extends InvalidArgumentException
{
    public static function because(string $reason): self
    {
        return new self($reason);
    }
}
