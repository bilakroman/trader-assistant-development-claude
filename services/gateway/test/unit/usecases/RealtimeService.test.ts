import { RealtimeService } from '../../../src/application/RealtimeService';
import { IdGenerator } from '../../../src/application/ports';
import { RunVersions } from '../../../src/domain/RunVersions';
import {
  CandleMessageParser,
  RunMessageParser,
  StrategyEventMessageParser,
} from '../../../src/domain/StreamMessageParsers';
import { candleMessage, eventMessage, RecordingLogger, runMessage } from '../support/fixtures';
import { RecordingMetrics } from '../support/RecordingMetrics';
import { RecordingSink } from '../support/RecordingSink';

const SUBSCRIBE = (channel: string): string =>
  JSON.stringify({
    action: 'subscribe',
    subscription: { channel, instrument: 'EURUSD', timeframe: 'M1' },
  });
const UNSUBSCRIBE = (channel: string): string =>
  JSON.stringify({
    action: 'unsubscribe',
    subscription: { channel, instrument: 'EURUSD', timeframe: 'M1' },
  });

class CountingIds implements IdGenerator {
  private count = 0;

  next(): string {
    this.count += 1;
    return `c${String(this.count)}`;
  }
}

const SESSION = 's1';
const flush = (): Promise<void> => new Promise((resolve) => setImmediate(resolve));
const types = (sink: RecordingSink): unknown[] =>
  sink.frames.map((frame) => (JSON.parse(frame) as { type: unknown }).type);

function newService(capacity = 100): RealtimeService {
  return new RealtimeService(
    new CountingIds(),
    new RecordingLogger(),
    new RecordingMetrics(),
    capacity,
  );
}

describe('RealtimeService', () => {
  it('answers subscribe and then delivers matching candles only', async () => {
    const service = newService();
    const sink = new RecordingSink();
    const connection = service.open(sink, SESSION);

    connection.receive(SUBSCRIBE('candles'));
    service.publish(new CandleMessageParser().parse(candleMessage()));
    service.publish(new StrategyEventMessageParser().parse(eventMessage()));
    await flush();

    expect(types(sink)).toEqual(['subscribed', 'candle']);
  });

  it('delivers strategy events to a strategy_events subscription', async () => {
    const service = newService();
    const sink = new RecordingSink();
    service.open(sink, SESSION).receive(SUBSCRIBE('strategy_events'));

    service.publish(new StrategyEventMessageParser().parse(eventMessage()));
    await flush();

    expect(types(sink)).toEqual(['subscribed', 'strategy_event']);
  });

  it('does not deliver a message produced before the subscription', async () => {
    const service = newService();
    const sink = new RecordingSink();
    const connection = service.open(sink, SESSION);

    service.publish(new CandleMessageParser().parse(candleMessage()));
    connection.receive(SUBSCRIBE('candles'));
    await flush();

    expect(types(sink)).toEqual(['subscribed']);
  });

  it('stops the flow after unsubscribe and answers unsubscribed', async () => {
    const service = newService();
    const sink = new RecordingSink();
    const connection = service.open(sink, SESSION);
    connection.receive(SUBSCRIBE('candles'));

    connection.receive(UNSUBSCRIBE('candles'));
    service.publish(new CandleMessageParser().parse(candleMessage()));
    await flush();

    expect(types(sink)).toEqual(['subscribed', 'unsubscribed']);
  });

  it('answers unsubscribe of an unknown subscription with UNKNOWN_SUBSCRIPTION', async () => {
    const service = newService();
    const sink = new RecordingSink();

    service.open(sink, SESSION).receive(UNSUBSCRIBE('candles'));
    await flush();

    expect(JSON.parse(sink.frames[0] ?? '')).toMatchObject({
      type: 'error',
      code: 'UNKNOWN_SUBSCRIPTION',
    });
  });

  it('answers an invalid frame with an error frame and keeps the connection', async () => {
    const service = newService();
    const sink = new RecordingSink();
    const connection = service.open(sink, SESSION);

    connection.receive('not json');
    connection.receive(SUBSCRIBE('candles'));
    await flush();

    expect(types(sink)).toEqual(['error', 'subscribed']);
    expect(JSON.parse(sink.frames[0] ?? '')).toMatchObject({ code: 'VALIDATION_FAILED' });
    expect(sink.closes).toEqual([]);
  });

  it('delivers nothing to a closed connection', async () => {
    const service = newService();
    const sink = new RecordingSink();
    const connection = service.open(sink, SESSION);
    connection.receive(SUBSCRIBE('candles'));
    connection.close();

    service.publish(new CandleMessageParser().parse(candleMessage()));
    await flush();

    expect(types(sink)).toEqual(['subscribed']);
  });

  it('closes a slow connection with 1013 without disturbing the others', async () => {
    const service = newService(2);
    const slow = new RecordingSink(true);
    const fast = new RecordingSink();
    service.open(slow, SESSION).receive(SUBSCRIBE('candles'));
    service.open(fast, SESSION).receive(SUBSCRIBE('candles'));

    for (let index = 0; index < 5; index += 1) {
      service.publish(new CandleMessageParser().parse(candleMessage()));
      await flush();
    }

    expect(slow.closes.map((close) => close.code)).toEqual([1013]);
    expect(types(fast)).toEqual(['subscribed', 'candle', 'candle', 'candle', 'candle', 'candle']);
  });

  it('closes every connection on shutdown', () => {
    const service = newService();
    const sink = new RecordingSink();
    service.open(sink, SESSION);

    service.closeAll();

    expect(sink.closes.map((close) => close.code)).toEqual([1001]);
  });
});

describe('RealtimeService, runs channel and sessions', () => {
  const SUBSCRIBE_RUNS = JSON.stringify({ action: 'subscribe', subscription: { channel: 'runs' } });

  function serviceWith(metrics: RecordingMetrics): RealtimeService {
    return new RealtimeService(new CountingIds(), new RecordingLogger(), metrics, 100);
  }

  it('delivers run state changes to a runs subscription and not to a candles subscription', async () => {
    const service = newService();
    const runs = new RecordingSink();
    const candles = new RecordingSink();
    service.open(runs, SESSION).receive(SUBSCRIBE_RUNS);
    service.open(candles, SESSION).receive(SUBSCRIBE('candles'));

    service.publish(new RunMessageParser(new RunVersions()).parse(runMessage()));
    await flush();

    expect(types(runs)).toEqual(['subscribed', 'run']);
    expect(types(candles)).toEqual(['subscribed']);
    expect(JSON.parse(runs.frames[0] ?? '')).toEqual({
      type: 'subscribed',
      subscription: { channel: 'runs' },
    });
  });

  it('ignores a stale run message', async () => {
    const service = newService();
    const sink = new RecordingSink();
    service.open(sink, SESSION).receive(SUBSCRIBE_RUNS);
    const parser = new RunMessageParser(new RunVersions());

    service.publish(parser.parse(runMessage({ state_version: 3 })));
    service.publish(parser.parse(runMessage({ state_version: 2 })));
    await flush();

    expect(types(sink)).toEqual(['subscribed', 'run']);
  });

  it('answers unsubscribe of runs and stops the flow', async () => {
    const service = newService();
    const sink = new RecordingSink();
    const connection = service.open(sink, SESSION);
    connection.receive(SUBSCRIBE_RUNS);

    connection.receive(
      JSON.stringify({ action: 'unsubscribe', subscription: { channel: 'runs' } }),
    );
    service.publish(new RunMessageParser(new RunVersions()).parse(runMessage()));
    await flush();

    expect(types(sink)).toEqual(['subscribed', 'unsubscribed']);
  });

  it('lists the sessions that have connections, each once', () => {
    const service = newService();
    service.open(new RecordingSink(), 's1');
    service.open(new RecordingSink(), 's1');
    const other = service.open(new RecordingSink(), 's2');

    expect(service.sessionIdsWithConnections()).toEqual(['s1', 's2']);
    expect(service.hasConnections('s2')).toBe(true);
    other.close();
    expect(service.hasConnections('s2')).toBe(false);
    expect(service.sessionIdsWithConnections()).toEqual(['s1']);
  });

  it('closes every connection of a session with the given code and leaves the others open', () => {
    const service = newService();
    const first = new RecordingSink();
    const second = new RecordingSink();
    const other = new RecordingSink();
    service.open(first, 's1');
    service.open(second, 's1');
    service.open(other, 's2');

    service.closeSession('s1', 4401, 'session ended');

    expect(first.closes).toEqual([{ code: 4401, reason: 'session ended' }]);
    expect(second.closes).toEqual([{ code: 4401, reason: 'session ended' }]);
    expect(other.closes).toEqual([]);
  });

  it('counts open connections and the frames by type', async () => {
    const metrics = new RecordingMetrics();
    const service = serviceWith(metrics);
    const connection = service.open(new RecordingSink(), SESSION);
    connection.receive(SUBSCRIBE_RUNS);
    service.publish(new RunMessageParser(new RunVersions()).parse(runMessage()));
    await flush();
    connection.close();
    connection.close();

    expect(metrics.opened).toBe(1);
    expect(metrics.closed).toBe(1);
    expect(metrics.framesSent).toEqual(['subscribed', 'run']);
  });
});
