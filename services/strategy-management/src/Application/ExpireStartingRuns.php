<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use Psr\Log\LoggerInterface;

/** Fails every run that has been starting for longer than the start timeout and sends run.stop for it. */
final readonly class ExpireStartingRuns
{
    public function __construct(
        private RunRepository $runs,
        private RunOutbox $outbox,
        private TransactionManager $transactions,
        private Clock $clock,
        private LoggerInterface $logger,
        private StartTimeout $timeout,
    ) {
    }

    /**
     * @return int the number of runs failed
     *
     * @throws RunStoreUnavailable
     */
    public function execute(): int
    {
        $now = $this->clock->now();
        $cutoff = $this->timeout->cutoffAt($now);
        $expired = $this->transactions->run(function () use ($cutoff, $now): int {
            $runs = $this->runs->startingCreatedAtOrBeforeForUpdate($cutoff);
            foreach ($runs as $run) {
                $run->expireStart($now);
                $this->runs->save($run);
                $this->outbox->recordStateChanges($run);
                $this->outbox->sendStop($run->id());
            }

            return count($runs);
        });
        if ($expired > 0) {
            $this->logger->warning('runs failed: no confirmation within the start timeout', ['runs' => $expired, 'timeout_seconds' => $this->timeout->seconds()]);
        }

        return $expired;
    }
}
