import { Candle, CandleRecord } from '../domain/Candle';
import { StrategyEvent, StrategyEventRecord } from '../domain/StrategyEvent';
import { InvalidPayloadError } from './errors';
import { PayloadReader } from './payload';

export type Channel = 'candles' | 'strategy_events';

export interface Subscription {
  readonly channel: Channel;
  readonly instrument: string;
  readonly timeframe: string;
}

export type ServerMessage =
  | { readonly kind: 'subscribed'; readonly channel: string }
  | { readonly kind: 'unsubscribed'; readonly channel: string }
  | { readonly kind: 'candle'; readonly candle: Candle }
  | { readonly kind: 'strategy_event'; readonly event: StrategyEvent }
  | { readonly kind: 'error'; readonly code: string; readonly message: string };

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
        return { kind: frame['type'], channel: this.channelOf(frame) };
      case 'candle':
        return {
          kind: 'candle',
          candle: new Candle(
            this.reader.record(frame['payload'], 'payload') as unknown as CandleRecord,
          ),
        };
      case 'strategy_event':
        return {
          kind: 'strategy_event',
          event: new StrategyEvent(
            this.reader.record(frame['payload'], 'payload') as unknown as StrategyEventRecord,
          ),
        };
      case 'error':
        return { kind: 'error', code: String(frame['code']), message: String(frame['message']) };
      default:
        throw new InvalidPayloadError('frame has an unknown type');
    }
  }

  private channelOf(frame: Record<string, unknown>): string {
    const subscription = this.reader.record(frame['subscription'], 'subscription');
    return String(subscription['channel']);
  }
}
