<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Amqp;

use AMQPEnvelope;
use AMQPException;
use AMQPQueue;
use StrategyManagement\Application\MessagingUnavailable;
use StrategyManagement\Application\StatusDelivery;
use StrategyManagement\Application\StatusQueue;

/** Reads `strategy-management.status` one message at a time with explicit acknowledgements. */
final class AmqpStatusQueue implements StatusQueue
{
    public function __construct(private readonly AmqpChannelProvider $channels, private readonly AmqpSettings $settings)
    {
    }

    public function fetch(): ?StatusDelivery
    {
        try {
            $envelope = $this->queue()->get();
        } catch (AMQPException $error) {
            $this->channels->discard();

            throw MessagingUnavailable::because($error->getMessage(), $error);
        }

        if (!$envelope instanceof AMQPEnvelope) {
            return null;
        }

        return new StatusDelivery($envelope->getDeliveryTag() ?? throw MessagingUnavailable::because('the broker delivered a message without a delivery tag'), $envelope->getBody());
    }

    public function acknowledge(StatusDelivery $delivery): void
    {
        try {
            $this->queue()->ack($delivery->tag());
        } catch (AMQPException $error) {
            $this->channels->discard();

            throw MessagingUnavailable::because($error->getMessage(), $error);
        }
    }

    public function deadLetter(StatusDelivery $delivery): void
    {
        try {
            $this->queue()->nack($delivery->tag(), AMQP_NOPARAM);
        } catch (AMQPException $error) {
            $this->channels->discard();

            throw MessagingUnavailable::because($error->getMessage(), $error);
        }
    }

    /** @throws MessagingUnavailable */
    private function queue(): AMQPQueue
    {
        $queue = new AMQPQueue($this->channels->get());
        $queue->setName($this->settings->statusQueue());

        return $queue;
    }
}
