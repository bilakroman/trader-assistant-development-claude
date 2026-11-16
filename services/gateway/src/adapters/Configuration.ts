import { KafkaCredentials } from './KafkaCredentials';

const DEFAULT_KAFKA_BOOTSTRAP = 'kafka:9092';
const DEFAULT_MARKET_DATA_URL = 'http://market-data:8080';
const DEFAULT_WS_OUT_BUFFER = 1000;
const DEFAULT_LOG_LEVEL = 'info';
const LOG_LEVELS = ['debug', 'info', 'warn', 'error'] as const;
export type LogLevel = (typeof LOG_LEVELS)[number];

/** Settings of the process, read from environment variables (docs/design.md, "Configuration"). */
export class Configuration {
  private constructor(
    readonly kafkaBootstrap: string,
    readonly kafkaCredentials: KafkaCredentials,
    readonly marketDataUrl: string,
    readonly wsOutBuffer: number,
    readonly logLevel: LogLevel,
  ) {}

  /** Throws Error on an invalid value so that the process fails at start. */
  static fromEnvironment(environment: Readonly<Record<string, string | undefined>>): Configuration {
    const level = environment['LOG_LEVEL'] ?? DEFAULT_LOG_LEVEL;
    const logLevel = LOG_LEVELS.find((candidate) => candidate === level);
    if (logLevel === undefined) {
      throw new Error(`LOG_LEVEL must be one of ${LOG_LEVELS.join(', ')}`);
    }
    const buffer = Number(environment['WS_OUT_BUFFER'] ?? DEFAULT_WS_OUT_BUFFER);
    if (!Number.isInteger(buffer) || buffer < 1) {
      throw new Error('WS_OUT_BUFFER must be a positive integer');
    }
    return new Configuration(
      environment['KAFKA_BOOTSTRAP'] ?? DEFAULT_KAFKA_BOOTSTRAP,
      KafkaCredentials.fromFile(environment['KAFKA_USERNAME'], environment['KAFKA_PASSWORD_FILE']),
      (environment['MARKET_DATA_URL'] ?? DEFAULT_MARKET_DATA_URL).replace(/\/+$/, ''),
      buffer,
      logLevel,
    );
  }
}
