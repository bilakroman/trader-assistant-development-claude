<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Support;

use RdKafka\Conf;
use RdKafka\Producer;
use RuntimeException;

/** Publishes to `strategy.events.v1` as the `strategy-execution` account: acks=all, idempotent, keyed by run id. */
final class EventProducer
{
    private const TOPIC = 'strategy.events.v1';
    private const FLUSH_TIMEOUT_MS = 15_000;

    private readonly Producer $producer;

    public function __construct()
    {
        $conf = new Conf();
        $conf->set('bootstrap.servers', IntegrationEnvironment::bootstrap());
        $conf->set('security.protocol', 'SASL_PLAINTEXT');
        $conf->set('sasl.mechanisms', 'SCRAM-SHA-512');
        $conf->set('sasl.username', 'strategy-execution');
        $conf->set('sasl.password', rtrim((string) file_get_contents(IntegrationEnvironment::producerPasswordFile()), "\r\n"));
        $conf->set('acks', 'all');
        $conf->set('enable.idempotence', 'true');
        $this->producer = new Producer($conf);
    }

    public function publish(string $runId, string $payload): void
    {
        $this->producer->newTopic(self::TOPIC)->produce(RD_KAFKA_PARTITION_UA, 0, $payload, $runId);
        $this->producer->poll(0);
    }

    public function flush(): void
    {
        if (RD_KAFKA_RESP_ERR_NO_ERROR !== $this->producer->flush(self::FLUSH_TIMEOUT_MS)) {
            throw new RuntimeException('messages could not be flushed to Kafka');
        }
    }
}
