<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Unit\Application;

use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;
use StrategyOutcomes\Application\InvalidPageRequest;
use StrategyOutcomes\Application\ListRunEvents;
use StrategyOutcomes\Application\ListRunEventsQuery;
use StrategyOutcomes\Application\StoreEvent;
use StrategyOutcomes\Domain\RunId;
use StrategyOutcomes\Tests\Support\EventFactory;
use StrategyOutcomes\Tests\Support\FixedClock;
use StrategyOutcomes\Tests\Support\InMemoryEventRepository;

final class ListRunEventsTest extends TestCase
{
    private const OTHER_RUN = '0b3d4c5e-1111-4222-8333-444455556666';

    public function testPagesFollowTheCursorAndEndWithNull(): void
    {
        $repository = $this->repositoryWith(range(5, 1));
        $useCase = new ListRunEvents($repository);
        $runId = RunId::fromString(EventFactory::RUN_ID);

        $first = $useCase->execute(ListRunEventsQuery::of($runId, 0, 2));
        $second = $useCase->execute(ListRunEventsQuery::of($runId, $first->nextAfterSequence()?->toInt() ?? -1, 2));
        $third = $useCase->execute(ListRunEventsQuery::of($runId, $second->nextAfterSequence()?->toInt() ?? -1, 2));

        self::assertSame([1, 2], $this->sequences($first->events()));
        self::assertSame(2, $first->nextAfterSequence()?->toInt());
        self::assertSame([3, 4], $this->sequences($second->events()));
        self::assertSame(4, $second->nextAfterSequence()?->toInt());
        self::assertSame([5], $this->sequences($third->events()));
        self::assertNull($third->nextAfterSequence());
    }

    public function testRunWithoutEventsYieldsAnEmptyPage(): void
    {
        $useCase = new ListRunEvents(new InMemoryEventRepository());

        $page = $useCase->execute(ListRunEventsQuery::of(RunId::fromString(EventFactory::RUN_ID), 0, 500));

        self::assertSame([], $page->events());
        self::assertNull($page->nextAfterSequence());
    }

    public function testOnlyTheEventsOfTheRequestedRunAreListed(): void
    {
        $repository = $this->repositoryWith([1, 2]);
        $repository->store(EventFactory::event(1, self::OTHER_RUN), (new FixedClock())->now());

        $page = (new ListRunEvents($repository))->execute(ListRunEventsQuery::of(RunId::fromString(self::OTHER_RUN), 0, 10));

        self::assertSame([1], $this->sequences($page->events()));
    }

    public function testCursorBeyondTheLastEventYieldsAnEmptyPage(): void
    {
        $useCase = new ListRunEvents($this->repositoryWith([1, 2]));

        $page = $useCase->execute(ListRunEventsQuery::of(RunId::fromString(EventFactory::RUN_ID), 2, 10));

        self::assertSame([], $page->events());
        self::assertNull($page->nextAfterSequence());
    }

    public function testQueryTakesDefaultsFromAbsentRequestValues(): void
    {
        $query = ListRunEventsQuery::fromRequestValues(EventFactory::RUN_ID, null, null);

        self::assertSame(0, $query->afterSequence());
        self::assertSame(500, $query->limit());
        self::assertSame(EventFactory::RUN_ID, $query->runId()->toString());
    }

    public function testQueryParsesRequestValues(): void
    {
        $query = ListRunEventsQuery::fromRequestValues(EventFactory::RUN_ID, '25', '1000');

        self::assertSame(25, $query->afterSequence());
        self::assertSame(1000, $query->limit());
    }

    #[DataProvider('invalidRequestValues')]
    public function testQueryRejectsOutOfRangeOrMalformedValues(string $runId, ?string $after, ?string $limit): void
    {
        $this->expectException(InvalidPageRequest::class);

        ListRunEventsQuery::fromRequestValues($runId, $after, $limit);
    }

    /** @return iterable<string, array{string, ?string, ?string}> */
    public static function invalidRequestValues(): iterable
    {
        yield 'run id not a uuid' => ['nope', null, null];
        yield 'negative cursor' => [EventFactory::RUN_ID, '-1', null];
        yield 'cursor not a number' => [EventFactory::RUN_ID, 'abc', null];
        yield 'empty cursor' => [EventFactory::RUN_ID, '', null];
        yield 'limit zero' => [EventFactory::RUN_ID, null, '0'];
        yield 'limit above the maximum' => [EventFactory::RUN_ID, null, '1001'];
        yield 'limit a decimal' => [EventFactory::RUN_ID, null, '1.5'];
        yield 'limit absurdly long' => [EventFactory::RUN_ID, null, '99999999999999999999'];
    }

    /**
     * @param list<int> $sequences
     */
    private function repositoryWith(array $sequences): InMemoryEventRepository
    {
        $repository = new InMemoryEventRepository();
        $store = new StoreEvent($repository, new FixedClock());
        foreach ($sequences as $sequence) {
            $store->execute(EventFactory::event($sequence));
        }

        return $repository;
    }

    /**
     * @param list<\StrategyOutcomes\Domain\StrategyEvent> $events
     *
     * @return list<int>
     */
    private function sequences(array $events): array
    {
        return array_map(static fn ($event): int => $event->sequence()->toInt(), $events);
    }
}
