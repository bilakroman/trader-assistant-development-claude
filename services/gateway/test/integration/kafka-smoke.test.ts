import { KafkaJS } from '@confluentinc/kafka-javascript';
import { randomUUID } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

const DEFAULT_BOOTSTRAP = 'kafka:9092';
const RECEIVE_TIMEOUT_MS = 30_000;
const ACKS_ALL = -1;

interface ReceivedMessage {
  readonly key: string;
  readonly value: string;
}

/** Creates a temporary topic (only the administrator may; the broker is secured since iteration 2), sends one message through it, reads it back, deletes the topic. */
class KafkaRoundTrip {
  readonly topic = `smoke.typescript.${randomUUID().slice(0, 12)}`;
  private readonly kafka: KafkaJS.Kafka;

  constructor(private readonly bootstrap: string) {
    this.kafka = new KafkaJS.Kafka({
      kafkaJS: {
        brokers: [bootstrap],
        sasl: {
          mechanism: 'scram-sha-512',
          username: 'admin',
          password: readFileSync(
            join(process.env['SECRETS_DIR'] ?? '/run/secrets', 'kafka_admin_password'),
            'utf8',
          ).trim(),
        },
      },
    });
  }

  /** The broker does not auto-create topics, so the topic is created explicitly. */
  async createTopic(): Promise<void> {
    const admin = this.kafka.admin();
    await admin.connect();
    try {
      await admin.createTopics({
        topics: [{ topic: this.topic, numPartitions: 1, replicationFactor: 1 }],
      });
    } finally {
      await admin.disconnect();
    }
  }

  async deleteTopic(): Promise<void> {
    const admin = this.kafka.admin();
    await admin.connect();
    try {
      await admin.deleteTopics({ topics: [this.topic] });
    } finally {
      await admin.disconnect();
    }
  }

  /** Delivery settings of contracts/streams.md: acks=all, idempotent producer. */
  async produce(key: string, value: string): Promise<void> {
    const producer = this.kafka.producer({ kafkaJS: { acks: ACKS_ALL, idempotent: true } });
    await producer.connect();
    try {
      await producer.send({ topic: this.topic, messages: [{ key, value }] });
    } finally {
      await producer.disconnect();
    }
  }

  async consumeOne(): Promise<ReceivedMessage> {
    const consumer = this.kafka.consumer({
      kafkaJS: { groupId: `smoke-${randomUUID().slice(0, 12)}`, fromBeginning: true },
    });
    await consumer.connect();
    try {
      const received = new Promise<ReceivedMessage>((resolve) => {
        void consumer.run({
          eachMessage: ({ message }) => {
            resolve({
              key: message.key?.toString() ?? '',
              value: message.value?.toString() ?? '',
            });
            return Promise.resolve();
          },
        });
      });
      await consumer.subscribe({ topics: [this.topic] });
      return await this.withTimeout(received);
    } finally {
      await consumer.disconnect();
    }
  }

  private async withTimeout<T>(promise: Promise<T>): Promise<T> {
    let timer: NodeJS.Timeout | undefined;
    const timeout = new Promise<never>((_, reject) => {
      timer = setTimeout(() => {
        reject(new Error(`no message received within ${String(RECEIVE_TIMEOUT_MS)} ms`));
      }, RECEIVE_TIMEOUT_MS);
    });
    try {
      return await Promise.race([promise, timeout]);
    } finally {
      clearTimeout(timer);
    }
  }
}

describe('@confluentinc/kafka-javascript against the pinned broker', () => {
  it('produces one message and consumes it back', async () => {
    const trip = new KafkaRoundTrip(process.env['KAFKA_BOOTSTRAP'] ?? DEFAULT_BOOTSTRAP);
    await trip.createTopic();
    try {
      await trip.produce('EURUSD:M1', '{"smoke": true}');

      const received = await trip.consumeOne();

      expect(received).toEqual({ key: 'EURUSD:M1', value: '{"smoke": true}' });
    } finally {
      await trip.deleteTopic();
    }
  });
});
