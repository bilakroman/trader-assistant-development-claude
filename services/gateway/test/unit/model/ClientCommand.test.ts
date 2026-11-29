import { ClientCommand } from '../../../src/domain/ClientCommand';
import { ValidationError } from '../../../src/domain/errors';

const SUBSCRIPTION = { channel: 'candles', instrument: 'EURUSD', timeframe: 'M1' };

describe('ClientCommand', () => {
  it('parses subscribe and unsubscribe frames', () => {
    const subscribe = ClientCommand.parse(
      JSON.stringify({ action: 'subscribe', subscription: SUBSCRIPTION }),
    );
    const unsubscribe = ClientCommand.parse(
      JSON.stringify({ action: 'unsubscribe', subscription: SUBSCRIPTION }),
    );

    expect(subscribe.action).toBe('subscribe');
    expect(unsubscribe.action).toBe('unsubscribe');
    expect(subscribe.subscription.key()).toBe('candles:EURUSD:M1');
  });

  it('parses a runs subscription, which has neither instrument nor timeframe', () => {
    const command = ClientCommand.parse(
      JSON.stringify({ action: 'subscribe', subscription: { channel: 'runs' } }),
    );

    expect(command.subscription.key()).toBe('runs');
    expect(JSON.stringify(command.subscription)).toBe('{"channel":"runs"}');
  });

  it('accepts an H1 subscription of another instrument', () => {
    const command = ClientCommand.parse(
      JSON.stringify({
        action: 'subscribe',
        subscription: { channel: 'candles', instrument: 'GBPUSD', timeframe: 'H1' },
      }),
    );

    expect(command.subscription.key()).toBe('candles:GBPUSD:H1');
  });

  it('accepts an M3 subscription', () => {
    const command = ClientCommand.parse(
      JSON.stringify({ action: 'subscribe', subscription: { ...SUBSCRIPTION, timeframe: 'M3' } }),
    );

    expect(command.subscription.key()).toBe('candles:EURUSD:M3');
  });

  it.each([
    ['a runs subscription with an instrument', { channel: 'runs', instrument: 'EURUSD' }],
    ['a runs subscription with a timeframe', { channel: 'runs', timeframe: 'M5' }],
    ['a candles subscription without a timeframe', { channel: 'candles', instrument: 'EURUSD' }],
  ])('rejects %s', (_name, subscription) => {
    expect(() =>
      ClientCommand.parse(JSON.stringify({ action: 'subscribe', subscription })),
    ).toThrow(ValidationError);
  });

  it.each([
    ['not JSON', 'hello'],
    ['a JSON array', '[]'],
    ['an unknown action', JSON.stringify({ action: 'ping', subscription: SUBSCRIPTION })],
    ['a missing subscription', JSON.stringify({ action: 'subscribe' })],
    [
      'an unknown channel',
      JSON.stringify({ action: 'subscribe', subscription: { ...SUBSCRIPTION, channel: 'x' } }),
    ],
    [
      'an extra member',
      JSON.stringify({ action: 'subscribe', subscription: SUBSCRIPTION, extra: 1 }),
    ],
    [
      'an extra subscription member',
      JSON.stringify({ action: 'subscribe', subscription: { ...SUBSCRIPTION, a: 1 } }),
    ],
    [
      'a bad timeframe',
      JSON.stringify({ action: 'subscribe', subscription: { ...SUBSCRIPTION, timeframe: 'H4' } }),
    ],
  ])('rejects %s', (_name, text) => {
    expect(() => ClientCommand.parse(text)).toThrow(ValidationError);
  });
});
