<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Application;

use PHPUnit\Framework\TestCase;
use StrategyManagement\Application\ConfiguredStrategyReadiness;
use StrategyManagement\Application\KnownStrategies;
use StrategyManagement\Application\RunDefaults;
use StrategyManagement\Domain\StrategyId;
use StrategyManagement\Domain\Timeframe;
use StrategyManagement\Tests\Support\RecordingLogger;

final class ConfiguredStrategyReadinessTest extends TestCase
{
    public function testIsReadyForAKnownStrategy(): void
    {
        $readiness = $this->readiness('demo-buy', new RecordingLogger());

        self::assertSame('strategy', $readiness->name());
        self::assertTrue($readiness->isReady());
    }

    public function testIsNotReadyForAnUnknownStrategyAndSaysWhyOnce(): void
    {
        $logger = new RecordingLogger();
        $readiness = $this->readiness('no-such-strategy', $logger);

        self::assertFalse($readiness->isReady());
        self::assertFalse($readiness->isReady());
        self::assertCount(1, $logger->recordsAt('error'));
    }

    public function testKnownStrategiesIncludeOnlyTheirIds(): void
    {
        $known = new KnownStrategies([StrategyId::fromString('demo-buy'), StrategyId::fromString('demo-sell')]);

        self::assertTrue($known->includes(StrategyId::fromString('demo-sell')));
        self::assertFalse($known->includes(StrategyId::fromString('demo-message')));
        self::assertSame('demo-buy, demo-sell', $known->describe());
    }

    private function readiness(string $configuredId, RecordingLogger $logger): ConfiguredStrategyReadiness
    {
        return new ConfiguredStrategyReadiness(
            new RunDefaults(StrategyId::fromString($configuredId), Timeframe::M5, []),
            new KnownStrategies([StrategyId::fromString('every-fifth-candle'), StrategyId::fromString('demo-buy')]),
            $logger,
        );
    }
}
