<?php

declare(strict_types=1);

namespace StrategyManagement\Domain;

/** Why a run reached its current state. */
enum StateReason: string
{
    case UserRequest = 'user_request';
    case Shutdown = 'shutdown';
    case ExecutorRestarted = 'executor_restarted';
    case ProcessExited = 'process_exited';
    case DataRewound = 'data_rewound';
    case StartTimeout = 'start_timeout';
    case StartRejected = 'start_rejected';
}
