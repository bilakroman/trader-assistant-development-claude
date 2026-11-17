<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use RuntimeException;

/** A message of the executor violates run-status.schema.json. */
final class InvalidExecutorMessage extends RuntimeException
{
    public static function because(string $reason): self
    {
        return new self($reason);
    }
}
