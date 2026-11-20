<?php

declare(strict_types=1);

namespace StrategyOutcomes\Adapters\Kafka;

use Psr\Log\LoggerInterface;
use Psr\Log\LogLevel;
use RdKafka\Conf;
use RdKafka\Exception as RdKafkaException;
use RdKafka\KafkaConsumer;
use RdKafka\TopicPartition;
use StrategyOutcomes\Application\Clock;
use StrategyOutcomes\Application\EventStream;
use StrategyOutcomes\Application\StreamFailure;
use StrategyOutcomes\Application\StreamMessage;

/** Consumer-group reader of the event topic over ext-rdkafka: manual commits, earliest offset for a new group. */
final class RdKafkaEventStream implements EventStream
{
    private const METADATA_TIMEOUT_MS = 1000;
    private const OFFSET_QUERY_TIMEOUT_MS = 2000;
    private const PROBE_INTERVAL_SECONDS = 10;
    private const SYSLOG_LEVELS = [
        0 => LogLevel::EMERGENCY, 1 => LogLevel::ALERT, 2 => LogLevel::CRITICAL, 3 => LogLevel::ERROR,
        4 => LogLevel::WARNING, 5 => LogLevel::NOTICE, 6 => LogLevel::INFO, 7 => LogLevel::DEBUG,
    ];

    private readonly KafkaConsumer $consumer;
    /** @var list<TopicPartition> */
    private array $assignment = [];
    private bool $brokersDown = false;
    private bool $metadataAnswered = false;
    private ?int $probedAt = null;

    public function __construct(
        private readonly KafkaSettings $settings,
        private readonly Clock $clock,
        private readonly LoggerInterface $logger,
    ) {
        $this->consumer = new KafkaConsumer($this->configuration());
        $this->consumer->subscribe([$settings->topic()]);
    }

    public function next(int $timeoutMs): ?StreamMessage
    {
        try {
            $message = $this->consumer->consume($timeoutMs);
        } catch (RdKafkaException $error) {
            throw StreamFailure::because($error->getMessage());
        }

        return match ($message->err) {
            RD_KAFKA_RESP_ERR_NO_ERROR => new StreamMessage($message->topic_name ?? '', $message->partition, $message->offset, $message->payload),
            RD_KAFKA_RESP_ERR__TIMED_OUT, RD_KAFKA_RESP_ERR__PARTITION_EOF => null,
            RD_KAFKA_RESP_ERR__FATAL => throw StreamFailure::because($message->errstr() ?? 'fatal consumer error'),
            default => $this->reportTransientError($message->errstr() ?? 'unknown consumer error'),
        };
    }

    public function commit(StreamMessage $message): void
    {
        try {
            $this->consumer->commit([new TopicPartition($message->topic(), $message->partition(), $message->offset() + 1)]);
        } catch (RdKafkaException $error) {
            throw StreamFailure::because($error->getMessage());
        }
    }

    public function isConnected(): bool
    {
        if ([] === $this->assignment || $this->brokersDown) {
            return false;
        }
        $now = $this->clock->now()->getTimestamp();
        if (null === $this->probedAt || $now - $this->probedAt >= self::PROBE_INTERVAL_SECONDS) {
            $this->probedAt = $now;
            $this->metadataAnswered = $this->brokerAnswers();
        }

        return $this->metadataAnswered;
    }

    public function lag(): ?int
    {
        if ([] === $this->assignment) {
            return null;
        }
        try {
            $lag = 0;
            foreach ($this->consumer->getCommittedOffsets($this->assignment, self::OFFSET_QUERY_TIMEOUT_MS) as $partition) {
                $low = 0;
                $high = 0;
                $this->consumer->queryWatermarkOffsets($partition->getTopic(), $partition->getPartition(), $low, $high, self::OFFSET_QUERY_TIMEOUT_MS);
                $lag += max(0, $high - max($low, $partition->getOffset()));
            }

            return $lag;
        } catch (RdKafkaException $error) {
            $this->logger->warning('consumer lag could not be read', ['reason' => $error->getMessage()]);

            return null;
        }
    }

    public function close(): void
    {
        try {
            $this->consumer->close();
        } catch (RdKafkaException $error) {
            $this->logger->warning('the consumer could not leave its group cleanly', ['reason' => $error->getMessage()]);
        }
    }

    private function brokerAnswers(): bool
    {
        try {
            $this->consumer->getMetadata(false, null, self::METADATA_TIMEOUT_MS);

            return true;
        } catch (RdKafkaException) {
            return false;
        }
    }

    private function reportTransientError(string $reason): null
    {
        $this->logger->warning('kafka consumer error', ['reason' => $reason]);

        return null;
    }

    private function configuration(): Conf
    {
        $configuration = new Conf();
        foreach ($this->settings->toProperties() as $name => $value) {
            $configuration->set($name, $value);
        }
        $configuration->setRebalanceCb(function (KafkaConsumer $consumer, int $error, ?array $partitions = null): void {
            $this->onRebalance($consumer, $error, $partitions);
        });
        $configuration->setErrorCb(function (mixed $kafka, int $error, string $reason): void {
            $this->brokersDown = RD_KAFKA_RESP_ERR__ALL_BROKERS_DOWN === $error;
            $this->probedAt = null;
            $this->logger->warning('kafka client error', ['code' => $error, 'reason' => $reason]);
        });
        $configuration->setLogCb(function (mixed $kafka, int $level, string $facility, string $message): void {
            $this->logger->log(self::SYSLOG_LEVELS[$level] ?? LogLevel::INFO, 'librdkafka: '.$message, ['facility' => $facility]);
        });

        return $configuration;
    }

    /** @param array<TopicPartition>|null $partitions */
    private function onRebalance(KafkaConsumer $consumer, int $error, ?array $partitions): void
    {
        if (RD_KAFKA_RESP_ERR__ASSIGN_PARTITIONS === $error) {
            $consumer->assign($partitions);
            $this->assignment = array_values($partitions ?? []);
            $this->brokersDown = false;
            $this->logger->info('partitions assigned', ['count' => count($this->assignment)]);

            return;
        }
        $consumer->assign(null);
        $this->assignment = [];
        $this->logger->info('partitions revoked');
    }
}
