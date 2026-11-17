<?php

declare(strict_types=1);

namespace StrategyOutcomes\Domain;

use DomainException;

/** A strategy event, or one of its parts, breaks the rules of strategy-event.schema.json. */
final class InvalidStrategyEvent extends DomainException
{
    public static function because(string $reason): self
    {
        return new self($reason);
    }
}
