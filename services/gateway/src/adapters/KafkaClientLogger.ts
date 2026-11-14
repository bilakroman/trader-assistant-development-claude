import { KafkaJS } from '@confluentinc/kafka-javascript';
import { Logger } from '../application/ports';

/** Routes the log calls of the Kafka client into the JSON-line logger instead of the console. */
export class KafkaClientLogger implements KafkaJS.Logger {
  constructor(private readonly logger: Logger) {}

  info(message: string, extra?: object): void {
    this.logger.info(message, this.fieldsOf(extra));
  }

  error(message: string, extra?: object): void {
    this.logger.error(message, this.fieldsOf(extra));
  }

  warn(message: string, extra?: object): void {
    this.logger.warn(message, this.fieldsOf(extra));
  }

  debug(message: string, extra?: object): void {
    this.logger.debug(message, this.fieldsOf(extra));
  }

  namespace(): KafkaJS.Logger {
    return this;
  }

  setLogLevel(): void {
    // The level is decided by LOG_LEVEL of the process logger.
  }

  private fieldsOf(extra: object | undefined): { kafka_client?: string } {
    const name = (extra as { name?: unknown } | undefined)?.name;
    return typeof name === 'string' ? { kafka_client: name } : {};
  }
}
