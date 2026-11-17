<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Support;

use StrategyManagement\Application\OutboxEntry;
use StrategyManagement\Application\RunStoreUnavailable;
use StrategyManagement\Domain\RunSnapshot;

/** The state shared by the in-memory run repository, outbox and transaction manager of one test. */
final class InMemoryDatabase
{
    /** @var array<string, RunSnapshot> */
    public array $runs = [];
    /** @var list<string> run ids in creation order */
    public array $creationOrder = [];
    /** @var list<OutboxEntry> */
    public array $outbox = [];
    /** @var list<int> */
    public array $sent = [];
    public int $nextSequence = 1;
    public bool $unavailable = false;

    public function requireAvailable(): void
    {
        if ($this->unavailable) {
            throw RunStoreUnavailable::because('the test database is switched off');
        }
    }
}
