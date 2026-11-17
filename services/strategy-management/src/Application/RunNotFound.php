<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use RuntimeException;

/** No run has the requested id. */
final class RunNotFound extends RuntimeException
{
    public static function withId(string $runId): self
    {
        return new self(sprintf('run %s does not exist', $runId));
    }
}
