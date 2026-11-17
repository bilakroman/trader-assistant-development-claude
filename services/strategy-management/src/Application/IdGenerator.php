<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

/** Source of new identifiers (UUIDs), injected so that tests are repeatable. */
interface IdGenerator
{
    public function newId(): string;
}
