<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use Psr\Log\LoggerInterface;
use StrategyManagement\Domain\IllegalRunTransition;
use StrategyManagement\Domain\Run;

/**
 * `run.status`: applies the status to its run (rows of the transition table). A status that does not fit the
 * run's state is logged at warning level and ignored; `running` for a terminal run also sends run.stop, so that no
 * orphan process remains (commands.md, rule 3).
 */
final readonly class ApplyExecutorStatus
{
    public function __construct(
        private RunRepository $runs,
        private RunOutbox $outbox,
        private TransactionManager $transactions,
        private Clock $clock,
        private LoggerInterface $logger,
    ) {
    }

    /** @throws RunStoreUnavailable */
    public function execute(ExecutorStatus $status): void
    {
        $this->transactions->run(function () use ($status): void {
            $run = $this->runs->findForUpdate($status->runId());
            if (null === $run) {
                $this->logger->warning('status for an unknown run ignored', ['run_id' => $status->runId()->toString(), 'status' => $status->state()->value]);

                return;
            }
            try {
                $this->apply($run, $status);
            } catch (IllegalRunTransition $error) {
                $this->ignore($run, $status, $error);

                return;
            }
            $this->runs->save($run);
            $this->outbox->recordStateChanges($run);
        });
    }

    private function apply(Run $run, ExecutorStatus $status): void
    {
        $now = $this->clock->now();
        match ($status->state()) {
            ExecutorState::Running => $run->confirmRunning($now),
            ExecutorState::Stopped => $run->markStopped($status->reason(), $now),
            ExecutorState::Failed => $run->markFailed($status->reason(), $now),
        };
    }

    private function ignore(Run $run, ExecutorStatus $status, IllegalRunTransition $error): void
    {
        $this->logger->warning('status does not fit the run and is ignored', [
            'run_id' => $run->id()->toString(),
            'status' => $status->state()->value,
            'run_state' => $run->state()->value,
            'reason' => $error->getMessage(),
        ]);
        if (ExecutorState::Running === $status->state() && $run->state()->isTerminal()) {
            $this->outbox->sendStop($run->id());
        }
    }
}
