<?php

declare(strict_types=1);

namespace StrategyManagement\Domain;

/** The states a run reaches in iteration 2. Active: starting, running, stopping. Terminal: stopped, failed. */
enum RunState: string
{
    case Starting = 'starting';
    case Running = 'running';
    case Stopping = 'stopping';
    case Stopped = 'stopped';
    case Failed = 'failed';

    public function isActive(): bool
    {
        return match ($this) {
            self::Starting, self::Running, self::Stopping => true,
            self::Stopped, self::Failed => false,
        };
    }

    public function isTerminal(): bool
    {
        return !$this->isActive();
    }
}
