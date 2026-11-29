<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Unit\Domain;

use PHPUnit\Framework\TestCase;
use StrategyOutcomes\Domain\Timeframe;
use StrategyOutcomes\Tests\Support\ContractSchemas;

final class TimeframeTest extends TestCase
{
    public function testTheCasesAreTheContractEnumInItsOrder(): void
    {
        $codes = array_map(static fn (Timeframe $timeframe): string => $timeframe->value, Timeframe::cases());

        self::assertSame((new ContractSchemas())->timeframes(), $codes);
    }

    public function testM3IsACode(): void
    {
        self::assertTrue(Timeframe::isCode('M3'));
    }

    public function testUnknownValuesAreNotCodes(): void
    {
        self::assertFalse(Timeframe::isCode('M2'));
        self::assertFalse(Timeframe::isCode('m3'));
        self::assertFalse(Timeframe::isCode(3));
        self::assertFalse(Timeframe::isCode(null));
    }
}
