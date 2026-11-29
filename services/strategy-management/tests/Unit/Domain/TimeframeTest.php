<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Domain;

use PHPUnit\Framework\Attributes\DataProvider;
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

    #[DataProvider('contractCodes')]
    public function testEveryContractCodeIsAcceptedIncludingM3(string $code): void
    {
        self::assertSame($code, Timeframe::tryFrom($code)?->value);
    }

    /** @return iterable<string, array{string}> */
    public static function contractCodes(): iterable
    {
        foreach ((new ContractSchemas())->timeframes() as $code) {
            yield $code => [$code];
        }
    }

    #[DataProvider('unknownCodes')]
    public function testAnUnknownCodeIsRejected(string $code): void
    {
        self::assertNull(Timeframe::tryFrom($code));
    }

    /** @return iterable<string, array{string}> */
    public static function unknownCodes(): iterable
    {
        yield 'M2, not in the contract' => ['M2'];
        yield 'lower case' => ['m3'];
        yield 'H4' => ['H4'];
    }

    public function testDescribeAllNamesEveryCodeInContractOrder(): void
    {
        self::assertSame('M1, M3, M5, M15, H1', Timeframe::describeAll());
    }
}
