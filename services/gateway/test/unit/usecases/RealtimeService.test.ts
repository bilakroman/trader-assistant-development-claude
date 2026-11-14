import { RealtimeService } from '../../../src/application/RealtimeService';
import { IdGenerator } from '../../../src/application/ports';
import {
  CandleMessageParser,
  StrategyEventMessageParser,
} from '../../../src/domain/StreamMessageParsers';
import { candleMessage, eventMessage, RecordingLogger } from '../support/fixtures';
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

const flush = (): Promise<void> => new Promise((resolve) => setImmediate(resolve));
const types = (sink: RecordingSink): unknown[] =>
  sink.frames.map((frame) => (JSON.parse(frame) as { type: unknown }).type);

function newService(capacity = 100): RealtimeService {
  return new RealtimeService(new CountingIds(), new RecordingLogger(), capacity);
}

describe('RealtimeService', () => {
  it('answers subscribe and then delivers matching candles only', async () => {
    const service = newService();
    const sink = new RecordingSink();
    const connection = service.open(sink);

    connection.receive(SUBSCRIBE('candles'));
    service.publish(new CandleMessageParser().parse(candleMessage()));
    service.publish(new StrategyEventMessageParser().parse(eventMessage()));
    await flush();

    expect(types(sink)).toEqual(['subscribed', 'candle']);
  });

  it('delivers strategy events to a strategy_events subscription', async () => {
    const service = newService();
    const sink = new RecordingSink();
    service.open(sink).receive(SUBSCRIBE('strategy_events'));

    service.publish(new StrategyEventMessageParser().parse(eventMessage()));
    await flush();

    expect(types(sink)).toEqual(['subscribed', 'strategy_event']);
  });

  it('does not deliver a message produced before the subscription', async () => {
    const service = newService();
    const sink = new RecordingSink();
    const connection = service.open(sink);

    service.publish(new CandleMessageParser().parse(candleMessage()));
    connection.receive(SUBSCRIBE('candles'));
    await flush();

    expect(types(sink)).toEqual(['subscribed']);
  });

  it('stops the flow after unsubscribe and answers unsubscribed', async () => {
    const service = newService();
    const sink = new RecordingSink();
    const connection = service.open(sink);
    connection.receive(SUBSCRIBE('candles'));

    connection.receive(UNSUBSCRIBE('candles'));
    service.publish(new CandleMessageParser().parse(candleMessage()));
    await flush();

    expect(types(sink)).toEqual(['subscribed', 'unsubscribed']);
  });

  it('answers unsubscribe of an unknown subscription with UNKNOWN_SUBSCRIPTION', async () => {
    const service = newService();
    const sink = new RecordingSink();

    service.open(sink).receive(UNSUBSCRIBE('candles'));
    await flush();

    expect(JSON.parse(sink.frames[0] ?? '')).toMatchObject({
      type: 'error',
      code: 'UNKNOWN_SUBSCRIPTION',
    });
  });

  it('answers an invalid frame with an error frame and keeps the connection', async () => {
    const service = newService();
    const sink = new RecordingSink();
    const connection = service.open(sink);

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
    const connection = service.open(sink);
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
    service.open(slow).receive(SUBSCRIBE('candles'));
    service.open(fast).receive(SUBSCRIBE('candles'));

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
    service.open(sink);

    service.closeAll();

    expect(sink.closes.map((close) => close.code)).toEqual([1001]);
  });
});
