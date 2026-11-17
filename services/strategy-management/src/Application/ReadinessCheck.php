<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

/** One condition of readiness, for example "the database is reachable and migrations are applied". */
interface ReadinessCheck
{
    public function name(): string;

    public function isReady(): bool;
}
