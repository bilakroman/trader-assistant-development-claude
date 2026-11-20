import { KafkaJS } from '@confluentinc/kafka-javascript';
import { KafkaClientLogger } from './KafkaClientLogger';
import { KafkaCredentials } from './KafkaCredentials';
import { LiveFeed, Logger } from '../application/ports';
import { MalformedMessageError } from '../domain/errors';
import { LiveMessage } from '../domain/LiveMessage';
import { MessageParser } from '../domain/StreamMessageParsers';

/**
 * Consumer of one topic with its own group, starting at the latest offset. Offsets are committed
 * after the listener returns; a malformed message is logged with topic, partition and offset and skipped.
 */
export class KafkaLiveFeed implements LiveFeed {
  private readonly consumer: KafkaJS.Consumer;
  private started = false;

  constructor(
    bootstrap: string,
    credentials: KafkaCredentials,
    private readonly topic: string,
    groupId: string,
    private readonly parser: MessageParser,
    private readonly logger: Logger,
  ) {
    this.consumer = new KafkaJS.Kafka({
      kafkaJS: {
        brokers: [bootstrap],
        ...credentials.clientSettings(),
        logger: new KafkaClientLogger(logger),
        logLevel: KafkaJS.logLevel.INFO,
      },
    }).consumer({
      kafkaJS: { groupId, fromBeginning: false, autoCommit: true },
    });
  }

  async start(listener: (message: LiveMessage) => void): Promise<void> {
    await this.consumer.connect();
    await this.consumer.subscribe({ topics: [this.topic] });
    await this.consumer.run({
      eachMessage: ({ partition, message }) => {
        this.handle(partition, message.offset, message.value?.toString('utf8') ?? '', listener);
        return Promise.resolve();
      },
    });
    this.started = true;
  }

  async stop(): Promise<void> {
    this.started = false;
    await this.consumer.disconnect();
  }

  isConnected(): boolean {
    return this.started && this.consumer.assignment().length > 0;
  }

  private handle(
    partition: number,
    offset: string,
    value: string,
    listener: (message: LiveMessage) => void,
  ): void {
    try {
      listener(this.parser.parse(value));
    } catch (error) {
      this.logger.error(
        error instanceof MalformedMessageError
          ? 'malformed message skipped'
          : 'message handling failed',
        {
          topic: this.topic,
          partition,
          offset,
          reason: error instanceof Error ? error.message : 'unknown error',
        },
      );
    }
  }
}
