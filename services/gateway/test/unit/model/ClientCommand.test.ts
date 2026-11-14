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
      JSON.stringify({ action: 'subscribe', subscription: { ...SUBSCRIPTION, timeframe: 'H1' } }),
    ],
  ])('rejects %s', (_name, text) => {
    expect(() => ClientCommand.parse(text)).toThrow(ValidationError);
  });
});
