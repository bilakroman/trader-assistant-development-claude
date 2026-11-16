import { Configuration } from '../../../src/adapters/Configuration';

describe('Configuration', () => {
  it('uses the defaults of docs/design.md', () => {
    const configuration = Configuration.fromEnvironment({});

    expect(configuration).toMatchObject({
      kafkaBootstrap: 'kafka:9092',
      marketDataUrl: 'http://market-data:8080',
      wsOutBuffer: 1000,
      logLevel: 'info',
    });
  });

  it('reads the environment and trims a trailing slash of the URL', () => {
    const configuration = Configuration.fromEnvironment({
      KAFKA_BOOTSTRAP: 'k:1',
      MARKET_DATA_URL: 'http://md:1/',
      WS_OUT_BUFFER: '5',
      LOG_LEVEL: 'debug',
    });

    expect(configuration).toMatchObject({
      kafkaBootstrap: 'k:1',
      marketDataUrl: 'http://md:1',
      wsOutBuffer: 5,
      logLevel: 'debug',
    });
  });

  it.each([{ WS_OUT_BUFFER: '0' }, { WS_OUT_BUFFER: 'many' }, { LOG_LEVEL: 'loud' }])(
    'rejects %j',
    (environment) => {
      expect(() => Configuration.fromEnvironment(environment)).toThrow(Error);
    },
  );

  it('fails at start when only one of the Kafka account variables is set', () => {
    expect(() => Configuration.fromEnvironment({ KAFKA_USERNAME: 'gateway' })).toThrow('together');
  });
});
