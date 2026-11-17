<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use StrategyManagement\Domain\Instrument;
use StrategyManagement\Domain\RunMode;
use StrategyManagement\Domain\StrategyId;
use StrategyManagement\Domain\Timeframe;

/** What `POST /api/v1/runs` starts: the configured strategy, on its own timeframe, live, on a served instrument. */
final readonly class RunDefaults
{
    /** @param list<Instrument> $servedInstruments */
    public function __construct(
        private StrategyId $strategyId,
        private Timeframe $timeframe,
        private array $servedInstruments,
    ) {
    }

    public function strategyId(): StrategyId
    {
        return $this->strategyId;
    }

    public function timeframe(): Timeframe
    {
        return $this->timeframe;
    }

    public function mode(): RunMode
    {
        return RunMode::Live;
    }

    public function serves(Instrument $instrument): bool
    {
        foreach ($this->servedInstruments as $served) {
            if ($served->equals($instrument)) {
                return true;
            }
        }

        return false;
    }
}
