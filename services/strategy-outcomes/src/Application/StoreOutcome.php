<?php

declare(strict_types=1);

namespace StrategyOutcomes\Application;

/** What storing an event did. */
enum StoreOutcome
{
    case Stored;
    case Duplicate;
}
