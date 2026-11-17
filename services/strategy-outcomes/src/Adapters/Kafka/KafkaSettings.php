<?php

declare(strict_types=1);

namespace StrategyOutcomes\Adapters\Kafka;

use StrategyOutcomes\Adapters\Config\ConfigurationError;
use StrategyOutcomes\Adapters\Config\Environment;

/** Settings of the Kafka consumer. Without a user name no authentication is configured (tests only). */
final readonly class KafkaSettings
{
    private const DEFAULT_TOPIC = 'strategy.events.v1';
    private const DEFAULT_GROUP = 'strategy-outcomes';

    private function __construct(
        private string $bootstrapServers,
        private string $topic,
        private string $groupId,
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
            $environment->optional('KAFKA_GROUP_ID', self::DEFAULT_GROUP),
            $hasUsername ? $environment->required('KAFKA_USERNAME') : null,
            $hasUsername ? $environment->secret('KAFKA_PASSWORD') : null,
        );
    }

    public function topic(): string
    {
        return $this->topic;
    }

    /** @return array<string, string> librdkafka properties */
    public function toProperties(): array
    {
        $properties = [
            'bootstrap.servers' => $this->bootstrapServers,
            'group.id' => $this->groupId,
            'enable.auto.commit' => 'false',
            'auto.offset.reset' => 'earliest',
            'enable.partition.eof' => 'false',
            // Consumption pauses while the database is down; the group must not drop the consumer meanwhile.
            'max.poll.interval.ms' => '3600000',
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
