<?php

declare(strict_types=1);

namespace StrategyOutcomes\Application;

use RuntimeException;
use Throwable;

/** A stream message does not satisfy strategy-event-message.schema.json. */
final class InvalidEventMessage extends RuntimeException
{
    public static function because(string $reason, ?Throwable $previous = null): self
    {
        return new self($reason, 0, $previous);
    }
}
