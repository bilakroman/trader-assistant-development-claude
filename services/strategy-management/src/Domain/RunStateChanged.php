<?php

declare(strict_types=1);

namespace StrategyManagement\Domain;

/** Recorded by every state change of a run; `$previous` is null for the creation of the run. */
final readonly class RunStateChanged
{
    public function __construct(public RunSnapshot $run, public ?RunState $previous)
    {
    }
}
