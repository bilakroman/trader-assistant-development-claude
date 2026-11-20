<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Application;

use PHPUnit\Framework\TestCase;
use StrategyManagement\Application\RetryBackoff;

final class RetryBackoffTest extends TestCase
{
    public function testDelayDoublesFromOneSecond(): void
    {
        $backoff = new RetryBackoff();

        self::assertSame([1.0, 2.0, 4.0, 8.0], [$backoff->delayAfter(1), $backoff->delayAfter(2), $backoff->delayAfter(3), $backoff->delayAfter(4)]);
    }

    public function testDelayStopsGrowingAtTheCeiling(): void
    {
        self::assertSame(15.0, (new RetryBackoff())->delayAfter(100));
    }
}
