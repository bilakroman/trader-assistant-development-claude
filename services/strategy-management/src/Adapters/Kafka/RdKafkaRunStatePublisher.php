<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Kafka;

use Psr\Log\LoggerInterface;
use Psr\Log\LogLevel;
use RdKafka\Conf;
use RdKafka\Exception as RdKafkaException;
use RdKafka\Message;
use RdKafka\Producer;
use RdKafka\ProducerTopic;
use StrategyManagement\Application\Clock;
use StrategyManagement\Application\OutgoingMessage;
use StrategyManagement\Application\PublishFailed;
use StrategyManagement\Application\ReadinessCheck;
use StrategyManagement\Application\RunStatePublisher;

/** Producer of `strategy.runs.v1` over ext-rdkafka: `acks=all`, idempotent; returns after the delivery report. */
final class RdKafkaRunStatePublisher implements RunStatePublisher, ReadinessCheck
{
    private const POLL_MS = 100;
    private const DELIVERY_WAIT_SECONDS = 10.0;
    private const METADATA_TIMEOUT_MS = 1000;
    private const PROBE_INTERVAL_SECONDS = 10;
    private const SYSLOG_LEVELS = [
        0 => LogLevel::EMERGENCY, 1 => LogLevel::ALERT, 2 => LogLevel::CRITICAL, 3 => LogLevel::ERROR,
        4 => LogLevel::WARNING, 5 => LogLevel::NOTICE, 6 => LogLevel::INFO, 7 => LogLevel::DEBUG,
    ];

    private readonly Producer $producer;
    private readonly ProducerTopic $topic;
    private readonly DeliveryReport $report;
    private ?int $probedAt = null;
    private bool $metadataAnswered = false;

    public function __construct(KafkaSettings $settings, private readonly Clock $clock, private readonly LoggerInterface $logger)
    {
        $this->report = new DeliveryReport();
        $this->producer = new Producer($this->configuration($settings));
        $this->topic = $this->producer->newTopic($settings->topic());
    }

    public function publish(OutgoingMessage $message): void
    {
        $this->report->expectNext();
        try {
            $this->topic->produce(RD_KAFKA_PARTITION_UA, 0, $message->body(), $message->key());
        } catch (RdKafkaException $error) {
            throw PublishFailed::because($error->getMessage(), $error);
        }
        $deadline = microtime(true) + self::DELIVERY_WAIT_SECONDS;
        while (!$this->report->hasArrived() && microtime(true) < $deadline) {
            $this->producer->poll(self::POLL_MS);
        }
        if (!$this->report->hasArrived()) {
            throw PublishFailed::because('no delivery report within '.(int) self::DELIVERY_WAIT_SECONDS.' seconds');
        }
        $failure = $this->report->failure();
        if (null !== $failure) {
            throw PublishFailed::because($failure);
        }
    }

    public function name(): string
    {
        return 'kafka';
    }

    public function isReady(): bool
    {
        $now = $this->clock->now()->getTimestamp();
        if (null === $this->probedAt || $now - $this->probedAt >= self::PROBE_INTERVAL_SECONDS) {
            $this->probedAt = $now;
            $this->metadataAnswered = $this->brokerAnswers();
        }

        return $this->metadataAnswered;
    }

    private function brokerAnswers(): bool
    {
        try {
            $this->producer->getMetadata(false, null, self::METADATA_TIMEOUT_MS);

            return true;
        } catch (RdKafkaException) {
            return false;
        }
    }

    private function configuration(KafkaSettings $settings): Conf
    {
        $configuration = new Conf();
        foreach ($settings->toProperties() as $name => $value) {
            $configuration->set($name, $value);
        }
        $configuration->setDrMsgCb(function (Producer $producer, Message $message): void {
            $this->report->record(RD_KAFKA_RESP_ERR_NO_ERROR === $message->err ? null : (string) $message->errstr());
        });
        $configuration->setErrorCb(function (mixed $kafka, int $error, string $reason): void {
            $this->probedAt = null;
            $this->logger->warning('kafka client error', ['code' => $error, 'reason' => $reason]);
        });
        $configuration->setLogCb(function (mixed $kafka, int $level, string $facility, string $message): void {
            $this->logger->log(self::SYSLOG_LEVELS[$level] ?? LogLevel::INFO, 'librdkafka: '.$message, ['facility' => $facility]);
        });

        return $configuration;
    }
}
