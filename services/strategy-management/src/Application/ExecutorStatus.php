<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use StrategyManagement\Domain\RunId;
use StrategyManagement\Domain\StateReason;

/** `run.status`: the executor observed this state of a run. */
final readonly class ExecutorStatus implements ExecutorMessage
{
    public function __construct(
        private string $messageId,
        private RunId $runId,
        private ExecutorState $state,
        private ?StateReason $reason,
    ) {
    }

    public function messageId(): string
    {
        return $this->messageId;
    }

    public function runId(): RunId
    {
        return $this->runId;
    }

    public function state(): ExecutorState
    {
        return $this->state;
    }

    public function reason(): ?StateReason
    {
        return $this->reason;
    }
}
