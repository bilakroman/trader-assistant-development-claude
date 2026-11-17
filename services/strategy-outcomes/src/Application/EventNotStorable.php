<?php

declare(strict_types=1);

namespace StrategyOutcomes\Application;

use RuntimeException;
use Throwable;

/** The event store rejects this particular event (for example a value it cannot hold). Retrying cannot help. */
final class EventNotStorable extends RuntimeException
{
    public static function causedBy(Throwable $cause): self
    {
        return new self('the event store rejects the event: '.$cause->getMessage(), 0, $cause);
    }
}
