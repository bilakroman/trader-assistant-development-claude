<?php

declare(strict_types=1);

namespace StrategyManagement\Domain;

/** How a run is fed. Iteration 2 starts live runs only; historical is reserved. */
enum RunMode: string
{
    case Live = 'live';
    case Historical = 'historical';
}
