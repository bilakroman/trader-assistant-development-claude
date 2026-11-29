<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Support;

use DateTimeImmutable;
use StrategyManagement\Domain\Instrument;
use StrategyManagement\Domain\Run;
use StrategyManagement\Domain\RunId;
use StrategyManagement\Domain\RunMode;
use StrategyManagement\Domain\RunState;
use StrategyManagement\Domain\StrategyId;
use StrategyManagement\Domain\Timeframe;

/** Builds runs in a given state through legal transitions of the domain. */
final class RunFactory
{
    public const RUN_ID = '6f1c2a9e-3b7d-4c55-9a51-2d0f8e4b7c11';

    public static function starting(?DateTimeImmutable $at = null, string $id = self::RUN_ID, Timeframe $timeframe = Timeframe::M5): Run
    {
        $run = Run::requestStart(
            RunId::fromString($id),
            StrategyId::fromString('every-fifth-candle'),
            Instrument::fromString('EURUSD'),
            $timeframe,
            RunMode::Live,
            $at ?? new DateTimeImmutable('2026-11-13T10:00:00Z'),
        );
        $run->pullEvents();

        return $run;
    }

    public static function inState(RunState $state, ?DateTimeImmutable $at = null): Run
    {
        $at ??= new DateTimeImmutable('2026-11-13T10:00:00Z');
        $run = self::starting($at);
        $later = $at->modify('+1 second');
        match ($state) {
            RunState::Starting => null,
            RunState::Running => $run->confirmRunning($later),
            RunState::Stopping => $run->requestStop($later),
            RunState::Stopped => $run->markStopped(null, $later),
            RunState::Failed => $run->markFailed(null, $later),
        };
        $run->pullEvents();

        return $run;
    }
}
