import { Readiness } from '../../../src/application/Readiness';
import { CandleHistoryClient, LiveFeed } from '../../../src/application/ports';

class FakeFeed implements LiveFeed {
  constructor(private readonly connected: boolean) {}

  start(): Promise<void> {
    return Promise.resolve();
  }

  stop(): Promise<void> {
    return Promise.resolve();
  }

  isConnected(): boolean {
    return this.connected;
  }
}

class FakeHistory implements CandleHistoryClient {
  constructor(private readonly reachable: boolean) {}

  fetchCandles(): Promise<string> {
    return Promise.resolve('');
  }

  isReachable(): Promise<boolean> {
    return Promise.resolve(this.reachable);
  }
}

describe('Readiness', () => {
  it('is ready when both consumers are connected and market-data is reachable', async () => {
    const report = await new Readiness(
      new FakeFeed(true),
      new FakeFeed(true),
      new FakeHistory(true),
    ).report();

    expect(report).toEqual({ ready: true, checks: { kafka_consumers: 'ok', market_data: 'ok' } });
  });

  it('is not ready when one consumer is not connected', async () => {
    const report = await new Readiness(
      new FakeFeed(true),
      new FakeFeed(false),
      new FakeHistory(true),
    ).report();

    expect(report).toEqual({
      ready: false,
      checks: { kafka_consumers: 'unavailable', market_data: 'ok' },
    });
  });

  it('is not ready when market-data is unreachable', async () => {
    const report = await new Readiness(
      new FakeFeed(true),
      new FakeFeed(true),
      new FakeHistory(false),
    ).report();

    expect(report).toEqual({
      ready: false,
      checks: { kafka_consumers: 'ok', market_data: 'unavailable' },
    });
  });
});
