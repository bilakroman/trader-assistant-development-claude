<?php

declare(strict_types=1);

namespace StrategyManagement\Domain;

use DomainException;

/** The requested change is not a row of the transition table for the state the run is in. */
final class IllegalRunTransition extends DomainException
{
    public static function of(string $event, RunState $from): self
    {
        return new self(sprintf('%s is not allowed for a run that is %s', $event, $from->value));
    }
}
