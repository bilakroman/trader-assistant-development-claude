<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use StrategyManagement\Domain\InvalidRunValue;
use StrategyManagement\Domain\RunId;
use StrategyManagement\Domain\RunSnapshot;

/** `GET /api/v1/runs/{run_id}`. */
final readonly class GetRun
{
    public function __construct(private RunRepository $runs)
    {
    }

    /**
     * @throws InvalidRunValue     the id is malformed
     * @throws RunNotFound
     * @throws RunStoreUnavailable
     */
    public function execute(string $runId): RunSnapshot
    {
        $run = $this->runs->find(RunId::fromString($runId)) ?? throw RunNotFound::withId($runId);

        return $run->snapshot();
    }
}
