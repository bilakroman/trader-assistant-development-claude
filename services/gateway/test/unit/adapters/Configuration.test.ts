import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Configuration } from '../../../src/adapters/Configuration';

const directory = mkdtempSync(join(tmpdir(), 'gateway-config-'));
const secret = (name: string, content: string): string => {
  const path = join(directory, name);
  writeFileSync(path, content);
  return path;
};
const REQUIRED = {
  APP_ACCOUNT_FILE: secret('app_account', 'owner:$argon2id$placeholder'),
  SESSION_SIGNING_KEY_FILE: secret('signing_key', 'signing-key\n'),
  REDIS_PASSWORD_FILE: secret('redis_password', 'redis-password\n'),
};

describe('Configuration', () => {
  it('uses the defaults of docs/design.md', () => {
    const configuration = Configuration.fromEnvironment(REQUIRED);

    expect(configuration).toMatchObject({
      kafkaBootstrap: 'kafka:9092',
      marketDataUrl: 'http://market-data:8080',
      strategyManagementUrl: 'http://strategy-management:8080',
      strategyOutcomesUrl: 'http://strategy-outcomes:8080',
      redis: { host: 'redis', username: 'gateway', password: 'redis-password' },
      sessionSigningKey: 'signing-key',
      sessionIdleTimeoutSeconds: 7200,
      wsOutBuffer: 1000,
      logLevel: 'info',
    });
  });

  it('reads the environment and trims a trailing slash of the URL', () => {
    const configuration = Configuration.fromEnvironment({
      ...REQUIRED,
      KAFKA_BOOTSTRAP: 'k:1',
      MARKET_DATA_URL: 'http://md:1/',
      STRATEGY_MANAGEMENT_URL: 'http://sm:1/',
      STRATEGY_OUTCOMES_URL: 'http://so:1/',
      REDIS_HOST: 'cache',
      REDIS_USERNAME: 'sessions',
      SESSION_IDLE_TIMEOUT_SECONDS: '30',
      WS_OUT_BUFFER: '5',
      LOG_LEVEL: 'debug',
    });

    expect(configuration).toMatchObject({
      kafkaBootstrap: 'k:1',
      marketDataUrl: 'http://md:1',
      strategyManagementUrl: 'http://sm:1',
      strategyOutcomesUrl: 'http://so:1',
      redis: { host: 'cache', username: 'sessions' },
      sessionIdleTimeoutSeconds: 30,
      wsOutBuffer: 5,
      logLevel: 'debug',
    });
  });

  it.each([
    { WS_OUT_BUFFER: '0' },
    { WS_OUT_BUFFER: 'many' },
    { LOG_LEVEL: 'loud' },
    { SESSION_IDLE_TIMEOUT_SECONDS: '0' },
    { SESSION_IDLE_TIMEOUT_SECONDS: '2h' },
  ])('rejects %j', (override) => {
    expect(() => Configuration.fromEnvironment({ ...REQUIRED, ...override })).toThrow(Error);
  });

  it.each(['APP_ACCOUNT_FILE', 'SESSION_SIGNING_KEY_FILE', 'REDIS_PASSWORD_FILE'])(
    'fails at start without %s',
    (name) => {
      const environment = { ...REQUIRED, [name]: undefined };

      expect(() => Configuration.fromEnvironment(environment)).toThrow(name);
    },
  );

  it('fails at start when a secret file is empty', () => {
    const empty = secret('empty', '\n');

    expect(() =>
      Configuration.fromEnvironment({ ...REQUIRED, SESSION_SIGNING_KEY_FILE: empty }),
    ).toThrow('empty');
  });

  it('fails at start when only one of the Kafka account variables is set', () => {
    expect(() => Configuration.fromEnvironment({ ...REQUIRED, KAFKA_USERNAME: 'gateway' })).toThrow(
      'together',
    );
  });

  it.each([
    [7200, 60],
    [180, 60],
    [30, 10],
    [2, 1],
  ])('checks sessions with an idle timeout of %i s every %i s', (idle, interval) => {
    const configuration = Configuration.fromEnvironment({
      ...REQUIRED,
      SESSION_IDLE_TIMEOUT_SECONDS: String(idle),
    });

    expect(configuration.sessionCheckIntervalSeconds()).toBe(interval);
  });
});
