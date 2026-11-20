<?php

declare(strict_types=1);

namespace StrategyOutcomes\Application;

use StrategyOutcomes\Domain\StrategyEvent;

/** Stores a strategy event exactly once: a second delivery of the same event changes nothing. */
final readonly class StoreEvent
{
    public function __construct(private EventRepository $events, private Clock $clock)
    {
    }

    /**
     * @throws EventStoreUnavailable
     * @throws EventNotStorable
     */
    public function execute(StrategyEvent $event): StoreOutcome
    {
        return $this->events->store($event, $this->clock->now());
    }
}
