<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Amqp;

use StrategyManagement\Adapters\Config\ConfigurationError;
use StrategyManagement\Adapters\Config\Environment;

/** Connection and topology names of RabbitMQ (virtual host `trader`, exchanges and queues of commands.md). */
final readonly class AmqpSettings
{
    private const DEFAULT_PORT = '5672';
    private const DEFAULT_VHOST = 'trader';
    private const DEFAULT_COMMANDS_EXCHANGE = 'run.commands';
    private const DEFAULT_STATUS_QUEUE = 'strategy-management.status';

    private function __construct(
        private string $host,
        private int $port,
        private string $vhost,
        private string $username,
        private string $password,
        private string $commandsExchange,
        private string $statusQueue,
    ) {
    }

    public static function fromEnvironment(Environment $environment): self
    {
        $port = $environment->optional('RABBITMQ_PORT', self::DEFAULT_PORT);
        if (1 !== preg_match('/^\d{1,5}$/D', $port)) {
            throw ConfigurationError::because('RABBITMQ_PORT must be a port number');
        }

        return new self(
            $environment->required('RABBITMQ_URL_HOST'),
            (int) $port,
            $environment->optional('RABBITMQ_VHOST', self::DEFAULT_VHOST),
            $environment->required('RABBITMQ_USERNAME'),
            $environment->secret('RABBITMQ_PASSWORD'),
            $environment->optional('RABBITMQ_COMMANDS_EXCHANGE', self::DEFAULT_COMMANDS_EXCHANGE),
            $environment->optional('RABBITMQ_STATUS_QUEUE', self::DEFAULT_STATUS_QUEUE),
        );
    }

    public function commandsExchange(): string
    {
        return $this->commandsExchange;
    }

    public function statusQueue(): string
    {
        return $this->statusQueue;
    }

    /** @return array<string, string|int|float> the options of the AMQP extension */
    public function toConnectionOptions(): array
    {
        return [
            'host' => $this->host,
            'port' => $this->port,
            'vhost' => $this->vhost,
            'login' => $this->username,
            'password' => $this->password,
            'connect_timeout' => 3,
            'read_timeout' => 5,
            'write_timeout' => 5,
        ];
    }
}
