<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Domain;

use PHPUnit\Framework\TestCase;
use StrategyManagement\Domain\Timeframe;
use StrategyManagement\Tests\Support\ContractSchemas;

final class TimeframeTest extends TestCase
{
    public function testTheCasesAreTheContractEnumInItsOrder(): void
    {
        $codes = array_map(static fn (Timeframe $timeframe): string => $timeframe->value, Timeframe::cases());

        self::assertSame((new ContractSchemas())->timeframes(), $codes);
    }

    public function testM3IsAccepted(): void
    {
        self::assertSame(Timeframe::M3, Timeframe::tryFrom('M3'));
    }

    public function testAnUnknownCodeIsRejected(): void
    {
        self::assertNull(Timeframe::tryFrom('M2'));
        self::assertNull(Timeframe::tryFrom('m3'));
    }

    public function testDescribeAllNamesEveryCodeInContractOrder(): void
    {
        self::assertSame('M1, M3, M5, M15, H1', Timeframe::describeAll());
    }
}
