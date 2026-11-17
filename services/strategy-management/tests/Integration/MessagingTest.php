<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Integration;

use PHPUnit\Framework\TestCase;
use RdKafka\Conf;
use RdKafka\KafkaConsumer;
use RdKafka\TopicPartition;
use StrategyManagement\Adapters\Amqp\AmqpChannelProvider;
use StrategyManagement\Adapters\Amqp\AmqpCommandPublisher;
use StrategyManagement\Adapters\Amqp\AmqpSettings;
use StrategyManagement\Adapters\Amqp\AmqpStatusQueue;
use StrategyManagement\Adapters\Config\Environment;
use StrategyManagement\Adapters\Kafka\KafkaSettings;
use StrategyManagement\Adapters\Kafka\RdKafkaRunStatePublisher;
use StrategyManagement\Application\OutgoingDestination;
use StrategyManagement\Application\MessagingUnavailable;
use StrategyManagement\Application\OutgoingMessage;
use StrategyManagement\Application\RunMessages;
use StrategyManagement\Application\StatusDelivery;
use StrategyManagement\Domain\RunStateChanged;
use StrategyManagement\Tests\Support\ContractSchemas;
use StrategyManagement\Tests\Support\FixedClock;
use StrategyManagement\Tests\Support\IntegrationEnvironment;
use StrategyManagement\Tests\Support\RecordingLogger;
use StrategyManagement\Tests\Support\RunFactory;
use StrategyManagement\Tests\Support\SequentialIds;

/** The broker adapters against the compose RabbitMQ and Kafka, with the service's own accounts and the executor as peer. */
final class MessagingTest extends TestCase
{
    private const DEAD_LETTER_QUEUE = 'run.dead-letter';
    private const STATUS_ROUTING_KEY = 'strategy-management';

    private AmqpSettings $service;
    private AmqpSettings $executor;

    protected function setUp(): void
    {
        $this->service = AmqpSettings::fromEnvironment(IntegrationEnvironment::forGroup('unused'));
        $this->executor = AmqpSettings::fromEnvironment(IntegrationEnvironment::executorAmqp());
        $this->drain(new AmqpStatusQueue(new AmqpChannelProvider($this->service), $this->service));
        $this->drain(new AmqpStatusQueue(new AmqpChannelProvider($this->executor), $this->executor));
    }

    public function testACommandReachesTheExecutorQueueAsAValidPersistentMessage(): void
    {
        $publisher = new AmqpCommandPublisher(new AmqpChannelProvider($this->service), $this->service);
        $message = (new RunMessages(new FixedClock(), new SequentialIds()))->startCommand(RunFactory::starting()->snapshot());

        $publisher->publish($message);

        $delivery = (new AmqpStatusQueue(new AmqpChannelProvider($this->executor), $this->executor))->fetch();
        self::assertNotNull($delivery);
        self::assertSame($message->body(), $delivery->body());
        self::assertSame([], (new ContractSchemas())->errorsAgainstSchemaFile('run-command.schema.json', json_decode($delivery->body(), false, 512, JSON_THROW_ON_ERROR)));
    }

    public function testAStatusFromTheExecutorIsConsumedAndAcknowledgedOnce(): void
    {
        $this->publishStatus('{"hello":"status"}');
        $queue = new AmqpStatusQueue(new AmqpChannelProvider($this->service), $this->service);

        $delivery = $this->fetchWithin($queue);
        self::assertSame('{"hello":"status"}', $delivery->body());
        $queue->acknowledge($delivery);

        self::assertNull($queue->fetch(), 'an acknowledged message is not delivered again');
    }

    public function testADeadLetteredStatusLeavesTheQueueAndLandsInTheDeadLetterQueue(): void
    {
        $before = $this->queueDepth(self::DEAD_LETTER_QUEUE);
        $this->publishStatus('{"malformed":true}');
        $queue = new AmqpStatusQueue(new AmqpChannelProvider($this->service), $this->service);

        $queue->deadLetter($this->fetchWithin($queue));

        self::assertNull($queue->fetch());
        self::assertSame($before + 1, $this->waitForDepth(self::DEAD_LETTER_QUEUE, $before + 1));
    }

    public function testAnUnacknowledgedStatusIsRedeliveredAfterTheConnectionIsLost(): void
    {
        $this->publishStatus('{"hello":"again"}');
        $first = new AmqpChannelProvider($this->service);
        $firstQueue = new AmqpStatusQueue($first, $this->service);
        $this->fetchWithin($firstQueue);

        $first->discard();
        $secondQueue = new AmqpStatusQueue(new AmqpChannelProvider($this->service), $this->service);

        self::assertSame('{"hello":"again"}', $this->fetchWithin($secondQueue)->body());
    }

    public function testAnUnreachableBrokerIsReportedAsMessagingUnavailable(): void
    {
        $unreachable = AmqpSettings::fromEnvironment(new Environment([
            'RABBITMQ_URL_HOST' => '127.0.0.1',
            'RABBITMQ_PORT' => '1',
            'RABBITMQ_USERNAME' => 'strategy-management',
            'RABBITMQ_PASSWORD_FILE' => (getenv('SECRETS_DIR') ?: '/run/secrets').'/rabbitmq_strategy_management_password',
        ]));

        $this->expectException(MessagingUnavailable::class);

        (new AmqpStatusQueue(new AmqpChannelProvider($unreachable), $unreachable))->fetch();
    }

    public function testAStateMessageIsPublishedToKafkaUncompressedAndKeyedByTheRun(): void
    {
        $consumer = $this->gatewayConsumer();
        $topic = KafkaSettings::fromEnvironment(IntegrationEnvironment::forGroup('unused'))->topic();
        [$low, $high] = [0, 0];
        $consumer->queryWatermarkOffsets($topic, 0, $low, $high, 5000);
        $consumer->assign([new TopicPartition($topic, 0, $high)]);
        $publisher = new RdKafkaRunStatePublisher(KafkaSettings::fromEnvironment(IntegrationEnvironment::forGroup('unused')), new FixedClock(), new RecordingLogger());
        $change = new RunStateChanged(RunFactory::starting()->snapshot(), null);
        $message = (new RunMessages(new FixedClock(), new SequentialIds()))->stateChanged($change);

        $publisher->publish($message);

        $received = null;
        for ($attempt = 0; $attempt < 10 && null === $received; ++$attempt) {
            $record = $consumer->consume(1000);
            if (RD_KAFKA_RESP_ERR_NO_ERROR === $record->err && $record->key === $message->key()) {
                $received = $record;
            }
        }
        self::assertNotNull($received, 'the message must arrive on '.$topic);
        self::assertSame($message->body(), $received->payload);
        self::assertSame([], (new ContractSchemas())->errorsAgainstSchemaFile('run-message.schema.json', json_decode($received->payload, false, 512, JSON_THROW_ON_ERROR)));
        self::assertTrue($publisher->isReady());
    }

    private function publishStatus(string $body): void
    {
        (new AmqpCommandPublisher(new AmqpChannelProvider($this->executor), $this->executor))
            ->publish(new OutgoingMessage(OutgoingDestination::ExecutorCommands, self::STATUS_ROUTING_KEY, '00000000-0000-4000-8000-000000000001', $body));
    }

    private function drain(AmqpStatusQueue $queue): void
    {
        while (null !== ($delivery = $queue->fetch())) {
            $queue->acknowledge($delivery);
        }
    }

    private function fetchWithin(AmqpStatusQueue $queue): StatusDelivery
    {
        for ($attempt = 0; $attempt < 20; ++$attempt) {
            $delivery = $queue->fetch();
            if (null !== $delivery) {
                return $delivery;
            }
            usleep(100_000);
        }
        self::fail('no message arrived within two seconds');
    }

    private function queueDepth(string $queue): int
    {
        $context = stream_context_create(['http' => [
            'header' => 'Authorization: Basic '.base64_encode('admin:'.trim((string) file_get_contents(IntegrationEnvironment::adminPasswordFile()))),
            'timeout' => 5,
        ]]);
        $json = file_get_contents('http://'.(getenv('RABBITMQ_URL_HOST') ?: 'rabbitmq').':15672/api/queues/trader/'.$queue, false, $context);
        self::assertIsString($json);

        return (int) (json_decode($json, true, 512, JSON_THROW_ON_ERROR)['messages'] ?? 0);
    }

    private function waitForDepth(string $queue, int $expected): int
    {
        // The management statistics are refreshed every few seconds.
        for ($attempt = 0; $attempt < 30; ++$attempt) {
            if ($this->queueDepth($queue) >= $expected) {
                break;
            }
            usleep(500_000);
        }

        return $this->queueDepth($queue);
    }

    private function gatewayConsumer(): KafkaConsumer
    {
        $secrets = getenv('SECRETS_DIR') ?: '/run/secrets';
        $conf = new Conf();
        $conf->set('bootstrap.servers', IntegrationEnvironment::bootstrap());
        $conf->set('group.id', 'gateway');
        $conf->set('enable.auto.commit', 'false');
        $conf->set('security.protocol', 'SASL_PLAINTEXT');
        $conf->set('sasl.mechanisms', 'SCRAM-SHA-512');
        $conf->set('sasl.username', 'gateway');
        $conf->set('sasl.password', trim((string) file_get_contents($secrets.'/kafka_gateway_password')));

        return new KafkaConsumer($conf);
    }
}
