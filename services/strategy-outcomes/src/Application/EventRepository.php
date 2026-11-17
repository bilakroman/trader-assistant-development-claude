<?php

declare(strict_types=1);

namespace StrategyOutcomes\Application;

use DateTimeImmutable;
use StrategyOutcomes\Domain\RunId;
use StrategyOutcomes\Domain\StrategyEvent;

/** Persistence of strategy events. Owned by the application layer, implemented in adapters. */
interface EventRepository
{
    /**
     * Stores the event unless one with the same event id is already stored.
     *
     * @throws EventStoreUnavailable when the store cannot be reached or is failing
     * @throws EventNotStorable      when the store rejects the event itself, so retrying cannot help
     */
    public function store(StrategyEvent $event, DateTimeImmutable $storedAt): StoreOutcome;

    /**
     * Events of the run with a sequence above `$afterSequence`, ascending, at most `$limit` of them.
     *
     * @param positive-int $limit
     *
     * @return list<StrategyEvent>
     *
     * @throws EventStoreUnavailable when the store cannot be reached or is failing
     */
    public function findAfter(RunId $runId, int $afterSequence, int $limit): array;
}
