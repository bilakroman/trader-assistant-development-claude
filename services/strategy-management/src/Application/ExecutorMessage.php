<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

/** A message of the executor, parsed and validated. */
interface ExecutorMessage
{
    public function messageId(): string;
}
