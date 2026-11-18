<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Adapters;

use PHPUnit\Framework\TestCase;
use StrategyManagement\Adapters\Time\SystemClock;

final class SystemClockTest extends TestCase
{
    public function testTimeIsUtcAndCutToMilliseconds(): void
    {
        $now = (new SystemClock())->now();

        self::assertSame('UTC', $now->getTimezone()->getName());
        self::assertSame(0, (int) $now->format('u') % 1000);
    }

    public function testTimeAdvances(): void
    {
        $clock = new SystemClock();
        $first = $clock->now();
        usleep(3000);

        self::assertGreaterThan($first, $clock->now());
    }
}
