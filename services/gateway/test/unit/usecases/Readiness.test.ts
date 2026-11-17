import { Readiness } from '../../../src/application/Readiness';
import { LiveFeed } from '../../../src/application/ports';
import { InMemorySessionStore } from '../support/fakes';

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

function sessionsReachable(reachable: boolean): InMemorySessionStore {
  const store = new InMemorySessionStore();
  store.reachable = reachable;
  return store;
}

describe('Readiness', () => {
  it('is ready when the three consumers are connected and Redis is reachable', async () => {
    const report = await new Readiness(
      new FakeFeed(true),
      new FakeFeed(true),
      new FakeFeed(true),
      sessionsReachable(true),
    ).report();

    expect(report).toEqual({ ready: true, checks: { kafka_consumers: 'ok', redis: 'ok' } });
  });

  it.each([
    [false, true, true],
    [true, false, true],
    [true, true, false],
  ])(
    'is not ready when a consumer is not connected (%s, %s, %s)',
    async (candles, events, runs) => {
      const report = await new Readiness(
        new FakeFeed(candles),
        new FakeFeed(events),
        new FakeFeed(runs),
        sessionsReachable(true),
      ).report();

      expect(report).toEqual({
        ready: false,
        checks: { kafka_consumers: 'unavailable', redis: 'ok' },
      });
    },
  );

  it('is not ready when Redis is unreachable', async () => {
    const report = await new Readiness(
      new FakeFeed(true),
      new FakeFeed(true),
      new FakeFeed(true),
      sessionsReachable(false),
    ).report();

    expect(report).toEqual({
      ready: false,
      checks: { kafka_consumers: 'ok', redis: 'unavailable' },
    });
  });
});
