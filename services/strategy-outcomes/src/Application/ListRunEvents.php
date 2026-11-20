<?php

declare(strict_types=1);

namespace StrategyOutcomes\Application;

use StrategyOutcomes\Domain\EventPage;

/** Serves the stored events of a run, ordered by sequence and paged. */
final readonly class ListRunEvents
{
    public function __construct(private EventRepository $events)
    {
    }

    /** @throws EventStoreUnavailable */
    public function execute(ListRunEventsQuery $query): EventPage
    {
        // One extra event proves that another page exists, so the last page reports no cursor.
        $fetched = $this->events->findAfter($query->runId(), $query->afterSequence(), $query->limit() + 1);

        return EventPage::fromFetched($fetched, $query->limit());
    }
}
