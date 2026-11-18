<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use Throwable;

/** A broker did not confirm a message; it stays in the outbox. */
final class PublishFailed extends InfrastructureUnavailable
{
    public static function because(string $reason, ?Throwable $previous = null): self
    {
        return new self('the message was not confirmed: '.$reason, 0, $previous);
    }
}
