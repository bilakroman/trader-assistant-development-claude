<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Support;

use DateTimeImmutable;
use RuntimeException;
use StrategyOutcomes\Application\EventRepository;
use StrategyOutcomes\Application\EventStoreUnavailable;
use StrategyOutcomes\Application\StoreOutcome;
use StrategyOutcomes\Domain\RunId;
use StrategyOutcomes\Domain\StrategyEvent;

/** Test double of the repository port: keeps events in memory and can simulate an outage. */
final class InMemoryEventRepository implements EventRepository
{
    /** @var array<string, StrategyEvent> */
    private array $events = [];
    private int $failuresLeft = 0;
    private bool $readsFail = false;
    /** @var list<DateTimeImmutable> */
    private array $storedAt = [];

    public function failNextStores(int $times): void
    {
        $this->failuresLeft = $times;
    }

    public function failReads(): void
    {
        $this->readsFail = true;
    }

    public function store(StrategyEvent $event, DateTimeImmutable $storedAt): StoreOutcome
    {
        if ($this->failuresLeft > 0) {
            --$this->failuresLeft;
            throw EventStoreUnavailable::causedBy(new RuntimeException('connection refused'));
        }
        if (isset($this->events[$event->eventId()->toString()])) {
            return StoreOutcome::Duplicate;
        }
        $this->events[$event->eventId()->toString()] = $event;
        $this->storedAt[] = $storedAt;

        return StoreOutcome::Stored;
    }

    public function findAfter(RunId $runId, int $afterSequence, int $limit): array
    {
        if ($this->readsFail) {
            throw EventStoreUnavailable::causedBy(new RuntimeException('connection refused'));
        }
        $matching = array_filter(
            $this->events,
            static fn (StrategyEvent $event): bool => $event->runId()->equals($runId) && $event->sequence()->toInt() > $afterSequence,
        );
        usort($matching, static fn (StrategyEvent $a, StrategyEvent $b): int => $a->sequence()->toInt() <=> $b->sequence()->toInt());

        return array_slice($matching, 0, $limit);
    }

    public function count(): int
    {
        return count($this->events);
    }

    /** @return list<DateTimeImmutable> */
    public function storedAtTimes(): array
    {
        return $this->storedAt;
    }
}
