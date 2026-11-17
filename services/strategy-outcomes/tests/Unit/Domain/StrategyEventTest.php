<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Unit\Domain;

use PHPUnit\Framework\TestCase;
use StrategyOutcomes\Tests\Support\EventFactory;

final class StrategyEventTest extends TestCase
{
    public function testEventExposesItsParts(): void
    {
        $event = EventFactory::event(7);

        self::assertSame(EventFactory::RUN_ID, $event->runId()->toString());
        self::assertSame(7, $event->sequence()->toInt());
        self::assertSame('every-fifth-candle', $event->strategyId()->toString());
        self::assertSame('MARKER', $event->type()->value);
        self::assertSame('7', $event->text()->toString());
        self::assertSame('2026-01-05T05:04:00Z', $event->eventTime()->toString());
        self::assertSame(EventFactory::eventId(EventFactory::RUN_ID, 7), $event->eventId()->toString());
    }

    public function testEventWithoutDetailsHasNone(): void
    {
        self::assertNull(EventFactory::event(1, EventFactory::RUN_ID, null)->details());
    }
}
