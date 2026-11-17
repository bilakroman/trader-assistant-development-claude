<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

/** The relay's view of the outbox. */
interface OutboxStore
{
    /**
     * @return list<OutboxEntry> unsent messages, oldest first
     *
     * @throws RunStoreUnavailable
     */
    public function oldestPending(int $limit): array;

    /** @throws RunStoreUnavailable */
    public function markSent(int $sequence): void;

    /** @throws RunStoreUnavailable */
    public function pendingCount(): int;
}
