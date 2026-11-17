<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

/** The queue of executor statuses. */
interface StatusQueue
{
    /** @throws MessagingUnavailable */
    public function fetch(): ?StatusDelivery;

    /** @throws MessagingUnavailable */
    public function acknowledge(StatusDelivery $delivery): void;

    /** Rejects without requeue, so the broker moves the message to the dead-letter queue. @throws MessagingUnavailable */
    public function deadLetter(StatusDelivery $delivery): void;
}
