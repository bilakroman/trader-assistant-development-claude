<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use Throwable;

/** RabbitMQ did not answer. */
final class MessagingUnavailable extends InfrastructureUnavailable
{
    public static function because(string $reason, ?Throwable $previous = null): self
    {
        return new self('the message broker is unavailable: '.$reason, 0, $previous);
    }
}
