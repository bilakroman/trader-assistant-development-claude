<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

/** Records outgoing messages in the current transaction; the relay delivers them after the commit. */
interface Outbox
{
    public function record(OutgoingMessage $message): void;
}
