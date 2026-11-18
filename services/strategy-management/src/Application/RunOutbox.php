<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use Psr\Log\LoggerInterface;
use StrategyManagement\Domain\Run;
use StrategyManagement\Domain\RunId;

/** Records, in the transaction of a state change, the messages that change causes. */
final readonly class RunOutbox
{
    public function __construct(private Outbox $outbox, private RunMessages $messages, private RunMetrics $metrics, private LoggerInterface $logger)
    {
    }

    /** One run.state_changed message per change the run recorded since it was loaded. */
    public function recordStateChanges(Run $run): void
    {
        foreach ($run->pullEvents() as $change) {
            $this->outbox->record($this->messages->stateChanged($change));
            $this->metrics->stateChanged($change->run->state);
            $this->logger->info('run state changed', [
                'run_id' => $change->run->runId->toString(),
                'state' => $change->run->state->value,
                'previous_state' => $change->previous?->value,
                'state_version' => $change->run->stateVersion->toInt(),
            ]);
        }
    }

    public function sendStart(Run $run): void
    {
        $this->outbox->record($this->messages->startCommand($run->snapshot()));
    }

    public function sendStop(RunId $runId): void
    {
        $this->outbox->record($this->messages->stopCommand($runId));
    }
}
