import { describe, expect, it } from 'vitest';
import { MarketFeed, FeedObserver } from '../../../src/api/MarketFeed';
import { RestClient } from '../../../src/api/RestClient';
import { ServerMessageParser } from '../../../src/api/ServerMessage';
import { WebSocketClient } from '../../../src/api/WebSocketClient';
import { MarketSnapshot } from '../../../src/domain/MarketSnapshot';
import { FakeFetcher } from '../../support/FakeFetcher';
import { FakeSocketFactory } from '../../support/FakeSocketFactory';
import { Fixtures } from '../../support/fixtures';

class RecordingObserver implements FeedObserver {
  connection: boolean[] = [];
  snapshots: MarketSnapshot[] = [];

  onConnectionChange(connected: boolean): void {
    this.connection.push(connected);
  }
  onSnapshot(snapshot: MarketSnapshot): void {
    this.snapshots.push(snapshot);
  }
  get last(): MarketSnapshot {
    return this.snapshots.at(-1) ?? MarketSnapshot.empty();
  }
}

const T0 = '2026-01-05T00:00:00Z';
const T1 = '2026-01-05T00:01:00Z';
const flush = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

const setup = () => {
  const sockets = new FakeSocketFactory();
  const fetcher = new FakeFetcher();
  const feed = new MarketFeed(
    new RestClient(fetcher),
    new WebSocketClient(sockets, 'ws://page/ws', new ServerMessageParser()),
    { instrument: 'EURUSD', timeframe: 'M1' },
  );
  const observer = new RecordingObserver();
  feed.start(observer);
  return { sockets, fetcher, feed, observer };
};

const candleFrame = (openTime: string, sequence: number, close: string) => ({
  type: 'candle',
  payload: Fixtures.candle({ open_time: openTime, sequence, close }),
});

describe('MarketFeed loading order', () => {
  it('subscribes to candles and strategy_events once the socket opens', () => {
    const { sockets } = setup();

    sockets.serverOpens();

    expect(sockets.sent).toEqual([
      {
        action: 'subscribe',
        subscription: { channel: 'candles', instrument: 'EURUSD', timeframe: 'M1' },
      },
      {
        action: 'subscribe',
        subscription: { channel: 'strategy_events', instrument: 'EURUSD', timeframe: 'M1' },
      },
    ]);
  });

  it('requests the history only after both subscribed answers arrived', () => {
    const { sockets, fetcher } = setup();
    sockets.serverOpens();

    sockets.serverSends({
      type: 'subscribed',
      subscription: (sockets.sent[0] as { subscription: unknown }).subscription,
    });
    expect(fetcher.requests).toHaveLength(0);

    sockets.serverSends({
      type: 'subscribed',
      subscription: (sockets.sent[1] as { subscription: unknown }).subscription,
    });
    expect(fetcher.requests).toEqual(['/api/v1/candles?instrument=EURUSD&timeframe=M1']);
  });

  it('draws nothing while it buffers, then history, then the buffer in arrival order', async () => {
    const { sockets, fetcher, observer } = setup();
    sockets.serverOpens();
    sockets.serverConfirmsSubscriptions();

    sockets.serverSends(candleFrame(T0, 3, '1.09000'));
    sockets.serverSends(candleFrame(T1, 4, '1.09100'));
    sockets.serverSends({ type: 'strategy_event', payload: Fixtures.event({ event_time: T0 }) });
    expect(observer.snapshots).toHaveLength(0);

    fetcher.respond(200, {
      items: [Fixtures.candle({ open_time: T0, sequence: 1, close: '1.08500' })],
    });
    await flush();

    expect(observer.snapshots).toHaveLength(1);
    expect(observer.last.candleCount).toBe(2);
    expect(observer.last.candles[0]?.close).toBe('1.09000');
    expect(observer.last.lastClose()).toBe('1.09100');
    expect(observer.last.markerTimes()).toBe(T0);
  });

  it('lets the buffer win over history only by sequence', async () => {
    const { sockets, fetcher, observer } = setup();
    sockets.serverOpens();
    sockets.serverConfirmsSubscriptions();
    sockets.serverSends(candleFrame(T0, 1, '1.00000'));

    fetcher.respond(200, {
      items: [Fixtures.candle({ open_time: T0, sequence: 5, close: '1.08500' })],
    });
    await flush();

    expect(observer.last.lastClose()).toBe('1.08500');
  });

  it('applies live messages immediately after the history', async () => {
    const { sockets, fetcher, observer } = setup();
    sockets.serverOpens();
    sockets.serverConfirmsSubscriptions();
    fetcher.respond(200, { items: [Fixtures.candle({ open_time: T0, sequence: 1 })] });
    await flush();

    sockets.serverSends(candleFrame(T0, 2, '1.09500'));
    sockets.serverSends(candleFrame(T0, 2, '1.00000'));
    sockets.serverSends({ type: 'strategy_event', payload: Fixtures.event({ event_time: T0 }) });
    sockets.serverSends({ type: 'strategy_event', payload: Fixtures.event({ event_time: T0 }) });

    expect(observer.last.lastClose()).toBe('1.09500');
    expect(observer.last.markerCount).toBe(1);
  });

  it('keeps events that are not markers without drawing them', async () => {
    const { sockets, fetcher, observer } = setup();
    sockets.serverOpens();
    sockets.serverConfirmsSubscriptions();
    fetcher.respond(200, { items: [Fixtures.candle({ open_time: T0, sequence: 1 })] });
    await flush();

    sockets.serverSends({
      type: 'strategy_event',
      payload: Fixtures.event({ type: 'MESSAGE', event_time: T0 }),
    });

    expect(observer.last.markerCount).toBe(0);
  });

  it('reports the connection state', () => {
    const { sockets, observer } = setup();

    sockets.serverOpens();
    sockets.serverCloses();

    expect(observer.connection).toEqual([true, false]);
  });

  it('reports disconnected and draws nothing when the history request fails', async () => {
    const { sockets, fetcher, observer } = setup();
    sockets.serverOpens();
    sockets.serverConfirmsSubscriptions();

    fetcher.respond(502, {});
    await flush();

    expect(observer.connection).toEqual([true, false]);
    expect(observer.snapshots).toHaveLength(0);
    expect(sockets.closed).toBe(true);
  });

  it('ignores the history that arrives after stop', async () => {
    const { sockets, fetcher, feed, observer } = setup();
    sockets.serverOpens();
    sockets.serverConfirmsSubscriptions();

    feed.stop();
    fetcher.respond(200, { items: [Fixtures.candle()] });
    await flush();

    expect(observer.snapshots).toHaveLength(0);
    expect(sockets.closed).toBe(true);
  });

  it('ignores invalid frames and error frames', async () => {
    const { sockets, fetcher, observer } = setup();
    sockets.serverOpens();
    sockets.serverConfirmsSubscriptions();
    fetcher.respond(200, { items: [Fixtures.candle()] });
    await flush();

    sockets.serverSends('garbage');
    sockets.serverSends({ type: 'error', code: 'INTERNAL_ERROR', message: 'x' });

    expect(observer.snapshots).toHaveLength(1);
  });
});
