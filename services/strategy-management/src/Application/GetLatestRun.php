<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use StrategyManagement\Domain\RunSnapshot;

/** `GET /api/v1/runs/latest`: the most recently created run, active or not. */
final readonly class GetLatestRun
{
    public function __construct(private RunRepository $runs)
    {
    }

    /** @throws RunStoreUnavailable */
    public function execute(): ?RunSnapshot
    {
        return $this->runs->latest()?->snapshot();
    }
}
