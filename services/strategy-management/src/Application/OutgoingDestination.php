<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

/** Where an outbox message goes. */
enum OutgoingDestination: string
{
    case ExecutorCommands = 'executor_commands';
    case RunStates = 'run_states';
}
