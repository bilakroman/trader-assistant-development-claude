import { Instrument } from '../../../src/domain/Instrument';
import { Subscription } from '../../../src/domain/Subscription';
import { SubscriptionRegistry } from '../../../src/domain/SubscriptionRegistry';
import { Timeframe } from '../../../src/domain/Timeframe';

const CANDLES = Subscription.of('candles', Instrument.of('EURUSD'), Timeframe.of('M1'));
const EVENTS = Subscription.of('strategy_events', Instrument.of('EURUSD'), Timeframe.of('M1'));

describe('SubscriptionRegistry', () => {
  it('lists the connections subscribed to a subscription', () => {
    const registry = new SubscriptionRegistry();
    registry.add('a', CANDLES);
    registry.add('b', CANDLES);
    registry.add('b', EVENTS);

    expect(registry.subscribersOf(CANDLES)).toEqual(['a', 'b']);
    expect(registry.subscribersOf(EVENTS)).toEqual(['b']);
  });

  it('keeps one entry when a connection subscribes twice', () => {
    const registry = new SubscriptionRegistry();
    registry.add('a', CANDLES);
    registry.add('a', CANDLES);

    expect(registry.subscribersOf(CANDLES)).toEqual(['a']);
  });

  it('removes a subscription and reports whether it existed', () => {
    const registry = new SubscriptionRegistry();
    registry.add('a', CANDLES);

    expect(registry.remove('a', CANDLES)).toBe(true);
    expect(registry.remove('a', CANDLES)).toBe(false);
    expect(registry.subscribersOf(CANDLES)).toEqual([]);
  });

  it('forgets every subscription of a closed connection', () => {
    const registry = new SubscriptionRegistry();
    registry.add('a', CANDLES);
    registry.add('a', EVENTS);
    registry.add('b', CANDLES);

    registry.removeConnection('a');

    expect(registry.subscribersOf(CANDLES)).toEqual(['b']);
    expect(registry.subscribersOf(EVENTS)).toEqual([]);
  });

  it('delivers an event of the instrument to an events subscription whatever its timeframe', () => {
    const registry = new SubscriptionRegistry();
    registry.add('a', EVENTS);

    expect(registry.subscribersOf(Subscription.eventsOf(Instrument.of('EURUSD')))).toEqual(['a']);
  });

  it('does not deliver an event of another instrument', () => {
    const registry = new SubscriptionRegistry();
    registry.add('a', EVENTS);

    expect(registry.subscribersOf(Subscription.eventsOf(Instrument.of('GBPUSD')))).toEqual([]);
  });

  it('delivers an event once to a connection with two event subscriptions of one instrument', () => {
    const registry = new SubscriptionRegistry();
    registry.add('a', EVENTS);
    registry.add(
      'a',
      Subscription.of('strategy_events', Instrument.of('EURUSD'), Timeframe.of('M5')),
    );

    expect(registry.subscribersOf(Subscription.eventsOf(Instrument.of('EURUSD')))).toEqual(['a']);
  });

  it('keeps candles matched by instrument and timeframe', () => {
    const registry = new SubscriptionRegistry();
    registry.add('a', CANDLES);

    const otherTimeframe = Subscription.of('candles', Instrument.of('EURUSD'), Timeframe.of('M5'));
    expect(registry.subscribersOf(otherTimeframe)).toEqual([]);
  });
});
