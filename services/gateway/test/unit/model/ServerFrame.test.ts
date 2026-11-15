import { Instrument } from '../../../src/domain/Instrument';
import { ServerFrame } from '../../../src/domain/ServerFrame';
import { Subscription } from '../../../src/domain/Subscription';
import { Timeframe } from '../../../src/domain/Timeframe';

const SUBSCRIPTION = Subscription.of('candles', Instrument.of('EURUSD'), Timeframe.of('M5'));
const EXPECTED = { channel: 'candles', instrument: 'EURUSD', timeframe: 'M5' };

describe('ServerFrame', () => {
  it('serialises subscribed and unsubscribed answers', () => {
    expect(JSON.parse(ServerFrame.subscribed(SUBSCRIPTION).serialize())).toEqual({
      type: 'subscribed',
      subscription: EXPECTED,
    });
    expect(JSON.parse(ServerFrame.unsubscribed(SUBSCRIPTION).serialize())).toEqual({
      type: 'unsubscribed',
      subscription: EXPECTED,
    });
  });

  it('serialises an error frame', () => {
    expect(JSON.parse(ServerFrame.error('VALIDATION_FAILED', 'bad').serialize())).toEqual({
      type: 'error',
      code: 'VALIDATION_FAILED',
      message: 'bad',
    });
  });
});
