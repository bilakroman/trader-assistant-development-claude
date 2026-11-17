<?php

declare(strict_types=1);

namespace StrategyOutcomes\Domain;

/** One page of the events of a run, ordered by sequence, with the cursor of the next page. */
final readonly class EventPage
{
    /** @param list<StrategyEvent> $events */
    private function __construct(private array $events, private ?Sequence $next)
    {
    }

    /**
     * @param list<StrategyEvent> $fetched events after the cursor, ascending, at most one more than the page size
     *                                     (the extra one proves that another page exists)
     * @param positive-int        $size
     */
    public static function fromFetched(array $fetched, int $size): self
    {
        $events = array_slice($fetched, 0, $size);
        if (count($fetched) <= $size) {
            return new self($events, null);
        }

        return new self($events, $events[$size - 1]->sequence());
    }

    /** @return list<StrategyEvent> */
    public function events(): array
    {
        return $this->events;
    }

    public function nextAfterSequence(): ?Sequence
    {
        return $this->next;
    }
}
