<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Kafka;

use StrategyManagement\Adapters\Config\ConfigurationError;
use StrategyManagement\Adapters\Config\Environment;

/** Settings of the Kafka producer. Without a user name no authentication is configured (tests only). */
final readonly class KafkaSettings
{
    private const DEFAULT_TOPIC = 'strategy.runs.v1';
    private const DELIVERY_TIMEOUT_MS = '8000';

    private function __construct(
        private string $bootstrapServers,
        private string $topic,
        private ?string $username,
        private ?string $password,
    ) {
    }

    public static function fromEnvironment(Environment $environment): self
    {
        $hasUsername = $environment->has('KAFKA_USERNAME');
        if ($hasUsername !== $environment->has('KAFKA_PASSWORD_FILE')) {
            throw ConfigurationError::because('KAFKA_USERNAME and KAFKA_PASSWORD_FILE must be set together');
        }

        return new self(
            $environment->required('KAFKA_BOOTSTRAP'),
            $environment->optional('KAFKA_TOPIC', self::DEFAULT_TOPIC),
            $hasUsername ? $environment->required('KAFKA_USERNAME') : null,
            $hasUsername ? $environment->secret('KAFKA_PASSWORD') : null,
        );
    }

    public function topic(): string
    {
        return $this->topic;
    }

    /** @return array<string, string> librdkafka properties: acknowledged by all replicas, idempotent producer */
    public function toProperties(): array
    {
        $properties = [
            'bootstrap.servers' => $this->bootstrapServers,
            'acks' => 'all',
            'enable.idempotence' => 'true',
            // The broker image cannot load native compression libraries (read-only, no-exec /tmp): send uncompressed.
            'compression.codec' => 'none',
            'message.timeout.ms' => self::DELIVERY_TIMEOUT_MS,
            'log_level' => '6',
        ];
        if (null !== $this->username && null !== $this->password) {
            $properties += [
                'security.protocol' => 'SASL_PLAINTEXT',
                'sasl.mechanisms' => 'SCRAM-SHA-512',
                'sasl.username' => $this->username,
                'sasl.password' => $this->password,
            ];
        }

        return $properties;
    }
}
