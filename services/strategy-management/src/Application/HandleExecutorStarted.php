<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use Psr\Log\LoggerInterface;

/** `executor.started`: the new executor holds no runs, so every active run is stopped with `executor_restarted`. */
final readonly class HandleExecutorStarted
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
    public function execute(): void
    {
        $stopped = $this->transactions->run(function (): int {
            $active = $this->runs->allActiveForUpdate();
            foreach ($active as $run) {
                $run->executorRestarted($this->clock->now());
                $this->runs->save($run);
                $this->outbox->recordStateChanges($run);
            }

            return count($active);
        });
        $this->logger->info('executor started', ['runs_stopped' => $stopped]);
    }
}
