<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Unit\Application;

use PHPUnit\Framework\TestCase;
use StrategyOutcomes\Application\EventStoreUnavailable;
use StrategyOutcomes\Application\StoreEvent;
use StrategyOutcomes\Application\StoreOutcome;
use StrategyOutcomes\Tests\Support\EventFactory;
use StrategyOutcomes\Tests\Support\FixedClock;
use StrategyOutcomes\Tests\Support\InMemoryEventRepository;

final class StoreEventTest extends TestCase
{
    public function testNewEventIsStored(): void
    {
        $repository = new InMemoryEventRepository();
        $useCase = new StoreEvent($repository, new FixedClock());

        $outcome = $useCase->execute(EventFactory::event(1));

        self::assertSame(StoreOutcome::Stored, $outcome);
        self::assertSame(1, $repository->count());
    }

    public function testSameEventTwiceIsStoredOnce(): void
    {
        $repository = new InMemoryEventRepository();
        $useCase = new StoreEvent($repository, new FixedClock());
        $useCase->execute(EventFactory::event(1));

        $outcome = $useCase->execute(EventFactory::event(1));

        self::assertSame(StoreOutcome::Duplicate, $outcome);
        self::assertSame(1, $repository->count());
    }

    public function testStorageTimeComesFromTheClock(): void
    {
        $repository = new InMemoryEventRepository();
        $clock = new FixedClock();
        $useCase = new StoreEvent($repository, $clock);

        $useCase->execute(EventFactory::event(1));

        self::assertEquals([$clock->now()], $repository->storedAtTimes());
    }

    public function testAnOutageOfTheStoreReachesTheCaller(): void
    {
        $repository = new InMemoryEventRepository();
        $repository->failNextStores(1);
        $useCase = new StoreEvent($repository, new FixedClock());

        $this->expectException(EventStoreUnavailable::class);

        $useCase->execute(EventFactory::event(1));
    }
}
