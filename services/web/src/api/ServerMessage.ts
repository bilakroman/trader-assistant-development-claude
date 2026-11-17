import { Candle, CandleRecord } from '../domain/Candle';
import { RunRecord, RunState } from '../domain/RunState';
import { StrategyEvent, StrategyEventRecord } from '../domain/StrategyEvent';
import { InvalidPayloadError } from './errors';
import { PayloadReader } from './payload';

export type Subscription =
  | {
      readonly channel: 'candles' | 'strategy_events';
      readonly instrument: string;
      readonly timeframe: string;
    }
  | { readonly channel: 'runs' };

export type ServerMessage =
  | { readonly kind: 'subscribed'; readonly subscription: Subscription }
  | { readonly kind: 'unsubscribed'; readonly subscription: Subscription }
  | { readonly kind: 'candle'; readonly candle: Candle }
  | { readonly kind: 'strategy_event'; readonly event: StrategyEvent }
  | { readonly kind: 'run'; readonly run: RunState }
  | { readonly kind: 'error'; readonly code: string; readonly message: string };

/** Stable text identity of a subscription, to match `subscribed` answers with requests. */
export class SubscriptionKey {
  static of(subscription: Subscription): string {
    return subscription.channel === 'runs'
      ? 'runs'
      : `${subscription.channel}/${subscription.instrument}/${subscription.timeframe}`;
  }
}

/** Turns one text frame of contracts/ws-protocol.md into a typed message. */
export class ServerMessageParser {
  constructor(private readonly reader: PayloadReader = new PayloadReader()) {}

  parse(text: string): ServerMessage {
    let parsed: unknown;
    try {
      parsed = JSON.parse(text);
    } catch {
      throw new InvalidPayloadError('frame is not JSON');
    }
    const frame = this.reader.record(parsed, 'frame');
    switch (frame['type']) {
      case 'subscribed':
      case 'unsubscribed':
        return { kind: frame['type'], subscription: this.subscriptionOf(frame) };
      case 'candle':
        return {
          kind: 'candle',
          candle: new Candle(this.payloadOf(frame) as unknown as CandleRecord),
        };
      case 'strategy_event':
        return {
          kind: 'strategy_event',
          event: new StrategyEvent(this.payloadOf(frame) as unknown as StrategyEventRecord),
        };
      case 'run':
        return { kind: 'run', run: new RunState(this.payloadOf(frame) as unknown as RunRecord) };
      case 'error':
        return { kind: 'error', code: String(frame['code']), message: String(frame['message']) };
      default:
        throw new InvalidPayloadError('frame has an unknown type');
    }
  }

  private payloadOf(frame: Record<string, unknown>): Record<string, unknown> {
    return this.reader.record(frame['payload'], 'payload');
  }

  private subscriptionOf(frame: Record<string, unknown>): Subscription {
    const record = this.reader.record(frame['subscription'], 'subscription');
    const channel = record['channel'];
    if (channel === 'runs') {
      return { channel };
    }
    if (channel !== 'candles' && channel !== 'strategy_events') {
      throw new InvalidPayloadError('subscription has an unknown channel');
    }
    return {
      channel,
      instrument: this.reader.string(record['instrument'], 'subscription instrument'),
      timeframe: this.reader.string(record['timeframe'], 'subscription timeframe'),
    };
  }
}
