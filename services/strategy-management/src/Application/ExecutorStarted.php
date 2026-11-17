<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

/** `executor.started`: a new executor process started and holds no runs. */
final readonly class ExecutorStarted implements ExecutorMessage
{
    public function __construct(private string $messageId)
    {
    }

    public function messageId(): string
    {
        return $this->messageId;
    }
}
