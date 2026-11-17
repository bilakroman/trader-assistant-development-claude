<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Application;

use PHPUnit\Framework\TestCase;
use StrategyManagement\Application\RunDefaults;
use StrategyManagement\Domain\Instrument;
use StrategyManagement\Domain\RunMode;
use StrategyManagement\Domain\StrategyId;
use StrategyManagement\Domain\Timeframe;

final class RunDefaultsTest extends TestCase
{
    public function testServesOnlyTheConfiguredInstruments(): void
    {
        $defaults = new RunDefaults(StrategyId::fromString('every-fifth-candle'), Timeframe::M5, [Instrument::fromString('EURUSD'), Instrument::fromString('GBPUSD')]);

        self::assertTrue($defaults->serves(Instrument::fromString('GBPUSD')));
        self::assertFalse($defaults->serves(Instrument::fromString('USDJPY')));
    }

    public function testRunsAreLiveOnTheConfiguredStrategyAndTimeframe(): void
    {
        $defaults = new RunDefaults(StrategyId::fromString('every-fifth-candle'), Timeframe::M15, []);

        self::assertSame(RunMode::Live, $defaults->mode());
        self::assertSame('every-fifth-candle', $defaults->strategyId()->toString());
        self::assertSame(Timeframe::M15, $defaults->timeframe());
    }
}
