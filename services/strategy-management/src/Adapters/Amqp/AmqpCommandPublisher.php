<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Amqp;

use AMQPChannel;
use AMQPException;
use AMQPExchange;
use StrategyManagement\Application\CommandPublisher;
use StrategyManagement\Application\MessagingUnavailable;
use StrategyManagement\Application\OutgoingMessage;
use StrategyManagement\Application\PublishFailed;

/** Publishes commands to `run.commands` as persistent, mandatory messages and waits for the broker's confirm. */
final class AmqpCommandPublisher implements CommandPublisher
{
    private const CONFIRM_TIMEOUT_SECONDS = 5.0;
    private const CONTENT_TYPE = 'application/json';
    private const PERSISTENT = 2;

    public function __construct(private readonly AmqpChannelProvider $channels, private readonly AmqpSettings $settings)
    {
    }

    public function publish(OutgoingMessage $message): void
    {
        $channel = $this->channels->get();
        try {
            $this->send($channel, $message);
        } catch (AMQPException $error) {
            $this->channels->discard();

            throw PublishFailed::because($error->getMessage(), $error);
        } catch (MessagingUnavailable|PublishFailed $error) {
            $this->channels->discard();

            throw $error;
        }
    }

    private function send(AMQPChannel $channel, OutgoingMessage $message): void
    {
        $confirmed = false;
        $returned = false;
        $channel->setConfirmCallback(
            static function () use (&$confirmed): bool {
                $confirmed = true;

                return false;
            },
            static function (): bool {
                return false;
            },
        );
        $channel->setReturnCallback(static function () use (&$returned): bool {
            $returned = true;

            return true;
        });
        $exchange = new AMQPExchange($channel);
        $exchange->setName($this->settings->commandsExchange());
        $exchange->publish($message->body(), $message->key(), AMQP_MANDATORY, [
            'content_type' => self::CONTENT_TYPE,
            'delivery_mode' => self::PERSISTENT,
            'message_id' => $message->messageId(),
        ]);
        $channel->waitForConfirm(self::CONFIRM_TIMEOUT_SECONDS);
        if ($returned) {
            throw PublishFailed::because('the broker could not route the command to a queue');
        }
        if (!$confirmed) {
            throw PublishFailed::because('the broker did not confirm the command');
        }
    }
}
