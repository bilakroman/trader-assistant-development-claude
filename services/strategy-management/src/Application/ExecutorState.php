<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

/** The states an executor status reports. */
enum ExecutorState: string
{
    case Running = 'running';
    case Stopped = 'stopped';
    case Failed = 'failed';
}
