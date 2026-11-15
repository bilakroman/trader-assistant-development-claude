import { describe, expect, it } from 'vitest';
import { InvalidPayloadError } from '../../../src/api/errors';
import { ServerMessageParser } from '../../../src/api/ServerMessage';
import { ContractSchemas } from '../../support/ContractSchemas';
import { Fixtures } from '../../support/fixtures';

const SUBSCRIPTION = { channel: 'candles', instrument: 'EURUSD', timeframe: 'M1' };

describe('ServerMessageParser', () => {
  const parser = new ServerMessageParser();

  it('parses a subscribed answer', () => {
    expect(
      parser.parse(JSON.stringify({ type: 'subscribed', subscription: SUBSCRIPTION })),
    ).toEqual({
      kind: 'subscribed',
      channel: 'candles',
    });
  });

  it('parses a candle frame into a Candle', () => {
    const message = parser.parse(JSON.stringify({ type: 'candle', payload: Fixtures.candle() }));

    expect(message.kind === 'candle' && message.candle.close).toBe('1.08550');
  });

  it('parses a strategy event frame into a StrategyEvent', () => {
    const message = parser.parse(
      JSON.stringify({ type: 'strategy_event', payload: Fixtures.event() }),
    );

    expect(message.kind === 'strategy_event' && message.event.isMarker()).toBe(true);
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
