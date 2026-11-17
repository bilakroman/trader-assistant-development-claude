<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use StrategyManagement\Domain\InvalidRunValue;
use StrategyManagement\Domain\Run;
use StrategyManagement\Domain\RunId;
use StrategyManagement\Domain\RunSnapshot;
use StrategyManagement\Domain\RunState;

/**
 * `POST /api/v1/runs/{run_id}/stop`, idempotent. A starting or running run moves to stopping; a stopping run gets
 * its run.stop command again (commands.md, rule 4); a terminal run is returned unchanged and nothing is sent.
 */
final readonly class StopRun
{
    public function __construct(
        private RunRepository $runs,
        private RunOutbox $outbox,
        private TransactionManager $transactions,
        private Clock $clock,
    ) {
    }

    /**
     * @throws InvalidRunValue     the id is malformed
     * @throws RunNotFound
     * @throws RunStoreUnavailable
     */
    public function execute(string $runId): RunSnapshot
    {
        $id = RunId::fromString($runId);

        return $this->transactions->run(function () use ($id, $runId): RunSnapshot {
            $run = $this->runs->findForUpdate($id) ?? throw RunNotFound::withId($runId);
            match ($run->state()) {
                RunState::Stopped, RunState::Failed => null,
                RunState::Stopping => $this->outbox->sendStop($id),
                RunState::Starting, RunState::Running => $this->stop($run, $id),
            };

            return $run->snapshot();
        });
    }

    private function stop(Run $run, RunId $id): void
    {
        $run->requestStop($this->clock->now());
        $this->runs->save($run);
        $this->outbox->recordStateChanges($run);
        $this->outbox->sendStop($id);
    }
}
