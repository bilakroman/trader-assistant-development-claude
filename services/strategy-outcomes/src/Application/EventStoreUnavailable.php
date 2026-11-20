<?php

declare(strict_types=1);

namespace StrategyOutcomes\Application;

use RuntimeException;
use Throwable;

/** The event store cannot be reached or fails; the operation may succeed later. */
final class EventStoreUnavailable extends RuntimeException
{
    public static function causedBy(Throwable $cause): self
    {
        return new self('the event store is unavailable: '.$cause->getMessage(), 0, $cause);
    }
}
