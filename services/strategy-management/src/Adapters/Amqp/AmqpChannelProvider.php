<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Amqp;

use AMQPChannel;
use AMQPConnection;
use AMQPException;
use StrategyManagement\Application\MessagingUnavailable;

/**
 * The process's one AMQP connection and channel, in publisher-confirm mode. Opened on first use and again after a
 * failure: whoever sees an AMQP error calls `discard()`, and the next `get()` connects anew.
 */
final class AmqpChannelProvider
{
    private ?AMQPConnection $connection = null;
    private ?AMQPChannel $channel = null;

    public function __construct(private readonly AmqpSettings $settings)
    {
    }

    /** @throws MessagingUnavailable */
    public function get(): AMQPChannel
    {
        if (null !== $this->channel && null !== $this->connection && $this->connection->isConnected()) {
            return $this->channel;
        }
        $this->discard();
        try {
            $connection = new AMQPConnection($this->settings->toConnectionOptions());
            $connection->connect();
            $channel = new AMQPChannel($connection);
            $channel->confirmSelect();
        } catch (AMQPException $error) {
            throw MessagingUnavailable::because($error->getMessage(), $error);
        }
        $this->connection = $connection;
        $this->channel = $channel;

        return $channel;
    }

    public function isConnected(): bool
    {
        return null !== $this->connection && $this->connection->isConnected();
    }

    public function discard(): void
    {
        try {
            $this->connection?->disconnect();
        } catch (AMQPException) {
            // The connection is already gone; nothing is left to release.
        }
        $this->connection = null;
        $this->channel = null;
    }
}
