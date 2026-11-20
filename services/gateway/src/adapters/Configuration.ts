import { KafkaCredentials } from './KafkaCredentials';
import { secretFiles } from './SecretFile';

const DEFAULT_KAFKA_BOOTSTRAP = 'kafka:9092';
const DEFAULT_MARKET_DATA_URL = 'http://market-data:8080';
const DEFAULT_STRATEGY_MANAGEMENT_URL = 'http://strategy-management:8080';
const DEFAULT_STRATEGY_OUTCOMES_URL = 'http://strategy-outcomes:8080';
const DEFAULT_REDIS_HOST = 'redis';
const DEFAULT_REDIS_USERNAME = 'gateway';
const DEFAULT_REDIS_PORT = 6379;
const DEFAULT_WS_OUT_BUFFER = 1000;
const DEFAULT_SESSION_IDLE_TIMEOUT_SECONDS = 7200;
const SESSION_CHECK_INTERVAL_SECONDS = 60;
const IDLE_TIMEOUT_CHECKS = 3;
const DEFAULT_LOG_LEVEL = 'info';
const LOG_LEVELS = ['debug', 'info', 'warn', 'error'] as const;
export type LogLevel = (typeof LOG_LEVELS)[number];

/** Where the session store is and who the gateway is there. */
export interface RedisSettings {
  readonly host: string;
  readonly port: number;
  readonly username: string;
  readonly password: string;
}

/** Settings of the process, read from environment variables (docs/design.md, "Configuration"). */
export class Configuration {
  private constructor(
    readonly kafkaBootstrap: string,
    readonly kafkaCredentials: KafkaCredentials,
    readonly marketDataUrl: string,
    readonly strategyManagementUrl: string,
    readonly strategyOutcomesUrl: string,
    readonly redis: RedisSettings,
    readonly appAccountFile: string,
    readonly sessionSigningKey: string,
    readonly sessionIdleTimeoutSeconds: number,
    readonly wsOutBuffer: number,
    readonly logLevel: LogLevel,
  ) {}

  /** Throws Error on an invalid or missing value so that the process fails at start. */
  static fromEnvironment(environment: Readonly<Record<string, string | undefined>>): Configuration {
    const level = environment['LOG_LEVEL'] ?? DEFAULT_LOG_LEVEL;
    const logLevel = LOG_LEVELS.find((candidate) => candidate === level);
    if (logLevel === undefined) {
      throw new Error(`LOG_LEVEL must be one of ${LOG_LEVELS.join(', ')}`);
    }
    const appAccountFile = environment['APP_ACCOUNT_FILE'];
    if (appAccountFile === undefined || appAccountFile === '') {
      throw new Error('APP_ACCOUNT_FILE must name the account file');
    }
    return new Configuration(
      environment['KAFKA_BOOTSTRAP'] ?? DEFAULT_KAFKA_BOOTSTRAP,
      KafkaCredentials.fromFile(environment['KAFKA_USERNAME'], environment['KAFKA_PASSWORD_FILE']),
      Configuration.url(environment['MARKET_DATA_URL'], DEFAULT_MARKET_DATA_URL),
      Configuration.url(environment['STRATEGY_MANAGEMENT_URL'], DEFAULT_STRATEGY_MANAGEMENT_URL),
      Configuration.url(environment['STRATEGY_OUTCOMES_URL'], DEFAULT_STRATEGY_OUTCOMES_URL),
      {
        host: environment['REDIS_HOST'] ?? DEFAULT_REDIS_HOST,
        port: DEFAULT_REDIS_PORT,
        username: environment['REDIS_USERNAME'] ?? DEFAULT_REDIS_USERNAME,
        password: secretFiles.read(environment['REDIS_PASSWORD_FILE'], 'REDIS_PASSWORD_FILE'),
      },
      appAccountFile,
      secretFiles.read(environment['SESSION_SIGNING_KEY_FILE'], 'SESSION_SIGNING_KEY_FILE'),
      Configuration.positiveInteger(
        environment['SESSION_IDLE_TIMEOUT_SECONDS'],
        DEFAULT_SESSION_IDLE_TIMEOUT_SECONDS,
        'SESSION_IDLE_TIMEOUT_SECONDS',
      ),
      Configuration.positiveInteger(
        environment['WS_OUT_BUFFER'],
        DEFAULT_WS_OUT_BUFFER,
        'WS_OUT_BUFFER',
      ),
      logLevel,
    );
  }

  /**
   * How often open connections are checked: every 60 s, and often enough (a third of the idle timeout) that a
   * short idle timeout cannot run out between two checks of a session that has an open connection.
   */
  sessionCheckIntervalSeconds(): number {
    return Math.min(
      SESSION_CHECK_INTERVAL_SECONDS,
      Math.max(1, Math.floor(this.sessionIdleTimeoutSeconds / IDLE_TIMEOUT_CHECKS)),
    );
  }

  private static url(value: string | undefined, fallback: string): string {
    return (value ?? fallback).replace(/\/+$/, '');
  }

  private static positiveInteger(
    value: string | undefined,
    fallback: number,
    name: string,
  ): number {
    const number = Number(value ?? fallback);
    if (!Number.isInteger(number) || number < 1) {
      throw new Error(`${name} must be a positive integer`);
    }
    return number;
  }
}
