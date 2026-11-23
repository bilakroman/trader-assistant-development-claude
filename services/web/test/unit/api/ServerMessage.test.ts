import { describe, expect, it } from 'vitest';
import { InvalidPayloadError } from '../../../src/api/errors';
import {
  ServerMessageParser,
  SubscriptionKeys,
  Subscription,
} from '../../../src/api/ServerMessage';
import { ContractSchemas } from '../../support/ContractSchemas';
import { Fixtures } from '../../support/fixtures';

const SUBSCRIPTION: Subscription = { channel: 'candles', instrument: 'EURUSD', timeframe: 'M1' };
const SUBSCRIPTION_FRAME = SUBSCRIPTION;

describe('ServerMessageParser', () => {
  const parser = new ServerMessageParser();

  it('parses a subscribed answer', () => {
    expect(
      parser.parse(JSON.stringify({ type: 'subscribed', subscription: SUBSCRIPTION_FRAME })),
    ).toEqual({ kind: 'subscribed', subscription: SUBSCRIPTION });
  });

  it('parses a candle frame into a Candle', () => {
    const message = parser.parse(JSON.stringify({ type: 'candle', payload: Fixtures.candle() }));

    expect(message.kind === 'candle' && message.candle.close).toBe('1.08550');
  });

  it('parses a strategy event frame into a StrategyEvent', () => {
    const message = parser.parse(
      JSON.stringify({ type: 'strategy_event', payload: Fixtures.event() }),
    );

    expect(message.kind === 'strategy_event' && message.event.type === 'MARKER').toBe(true);
  });

  it('parses a subscribed answer of the runs channel, which has no instrument', () => {
    const message = parser.parse(
      JSON.stringify({ type: 'subscribed', subscription: { channel: 'runs' } }),
    );

    expect(message).toEqual({ kind: 'subscribed', subscription: { channel: 'runs' } });
  });

  it('parses a run frame into a RunState', () => {
    const message = parser.parse(JSON.stringify({ type: 'run', payload: Fixtures.run() }));

    expect(message.kind === 'run' && message.run.state).toBe('running');
    expect(message.kind === 'run' && message.run.timeframe.name).toBe('M5');
  });

  it('identifies subscriptions by a stable key', () => {
    expect(new SubscriptionKeys().of({ channel: 'runs' })).toBe('runs');
    expect(new SubscriptionKeys().of(SUBSCRIPTION)).toBe('candles/EURUSD/M1');
  });

  it('parses an error frame', () => {
    const message = parser.parse(
      JSON.stringify({ type: 'error', code: 'VALIDATION_FAILED', message: 'bad' }),
    );

    expect(message).toEqual({ kind: 'error', code: 'VALIDATION_FAILED', message: 'bad' });
  });

  it('rejects text that is not JSON', () => {
    expect(() => parser.parse('{nope')).toThrow(InvalidPayloadError);
  });

  it('rejects an unknown frame type', () => {
    expect(() => parser.parse('{"type":"mystery"}')).toThrow(InvalidPayloadError);
  });

  it('accepts every fixture live frame, and each one satisfies the server message schema', () => {
    const isServerMessage = new ContractSchemas().serverMessage();

    for (const frame of Fixtures.liveFrames()) {
      expect(isServerMessage(frame)).toBe(true);
      expect(() => parser.parse(JSON.stringify(frame))).not.toThrow();
    }
  });
});
