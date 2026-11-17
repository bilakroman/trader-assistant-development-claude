<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Amqp;

use StrategyManagement\Application\ReadinessCheck;

/** Ready when the worker holds an open connection to RabbitMQ. */
final readonly class AmqpReadiness implements ReadinessCheck
{
    public function __construct(private AmqpChannelProvider $channels)
    {
    }

    public function name(): string
    {
        return 'rabbitmq';
    }

    public function isReady(): bool
    {
        return $this->channels->isConnected();
    }
}
