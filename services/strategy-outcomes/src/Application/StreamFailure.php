<?php

declare(strict_types=1);

namespace StrategyOutcomes\Application;

use RuntimeException;

/** The event stream failed. */
final class StreamFailure extends RuntimeException
{
    public static function because(string $reason): self
    {
        return new self($reason);
    }
}
