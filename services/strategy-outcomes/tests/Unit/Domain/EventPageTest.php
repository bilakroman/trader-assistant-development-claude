<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Unit\Domain;

use PHPUnit\Framework\TestCase;
use StrategyOutcomes\Domain\EventPage;
use StrategyOutcomes\Tests\Support\EventFactory;

final class EventPageTest extends TestCase
{
    public function testPageWithFewerEventsThanItsSizeIsTheLast(): void
    {
        $page = EventPage::fromFetched([EventFactory::event(1), EventFactory::event(2)], 3);

        self::assertCount(2, $page->events());
        self::assertNull($page->nextAfterSequence());
    }

    public function testPageThatFillsItsSizeExactlyIsTheLastWhenNothingFollows(): void
    {
        $page = EventPage::fromFetched([EventFactory::event(1), EventFactory::event(2)], 2);

        self::assertNull($page->nextAfterSequence());
    }

    public function testOneEventBeyondTheSizeProvesAnotherPageAndIsNotPartOfThisOne(): void
    {
        $page = EventPage::fromFetched([EventFactory::event(1), EventFactory::event(2), EventFactory::event(3)], 2);

        self::assertCount(2, $page->events());
        self::assertSame(2, $page->nextAfterSequence()?->toInt());
    }

    public function testEmptyPageHasNoCursor(): void
    {
        $page = EventPage::fromFetched([], 5);

        self::assertSame([], $page->events());
        self::assertNull($page->nextAfterSequence());
    }
}
