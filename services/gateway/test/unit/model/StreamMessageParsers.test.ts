import { MalformedMessageError } from '../../../src/domain/errors';
import {
  CandleMessageParser,
  StrategyEventMessageParser,
} from '../../../src/domain/StreamMessageParsers';
import { CANDLE_PAYLOAD, EVENT_PAYLOAD, candleMessage, eventMessage } from '../support/fixtures';

describe('CandleMessageParser', () => {
  const parser = new CandleMessageParser();

  it('routes a candle by instrument and timeframe and passes the payload on unchanged', () => {
    const message = parser.parse(candleMessage());

    expect(message.subscription?.key()).toBe('candles:EURUSD:M1');
    expect(JSON.parse(message.frame)).toEqual({ type: 'candle', payload: CANDLE_PAYLOAD });
  });

  it('accepts a closed candle', () => {
    expect(() => parser.parse(candleMessage({}, 'candle.closed'))).not.toThrow();
  });

  it.each([
    ['not JSON', 'oops'],
    ['an unknown type', candleMessage({ type: 'candle.deleted' })],
    ['a wrong producer', candleMessage({ producer: 'x' })],
    ['a wrong schema_version', candleMessage({ schema_version: 2 })],
    ['a non-decimal price', candleMessage({ payload: { open: 1.08 } })],
    ['a sequence of zero', candleMessage({ payload: { sequence: 0 } })],
    ['a closed flag that contradicts the type', candleMessage({ payload: { is_closed: true } })],
    ['a bad open_time', candleMessage({ payload: { open_time: 'yesterday' } })],
  ])('rejects %s', (_name, value) => {
    expect(() => parser.parse(value)).toThrow(MalformedMessageError);
  });
});

describe('StrategyEventMessageParser', () => {
  const parser = new StrategyEventMessageParser();

  it('routes an event by details.instrument and details.timeframe', () => {
    const message = parser.parse(eventMessage());

    expect(message.subscription?.key()).toBe('strategy_events:EURUSD:M1');
    expect(JSON.parse(message.frame)).toEqual({ type: 'strategy_event', payload: EVENT_PAYLOAD });
  });

  it('passes on an unknown event type and unknown details', () => {
    const message = parser.parse(
      eventMessage({
        type: 'FUTURE',
        details: { instrument: 'EURUSD', timeframe: 'M1', extra: [1] },
      }),
    );

    expect(message.subscription?.key()).toBe('strategy_events:EURUSD:M1');
    expect(message.frame).toContain('"extra":[1]');
  });

  it('keeps an event without details but routes it nowhere', () => {
    expect(parser.parse(eventMessage({ details: undefined })).subscription).toBeUndefined();
  });

  it.each([
    ['an event_id that is not a UUID', eventMessage({ event_id: 'x' })],
    ['a missing content', eventMessage({ content: undefined })],
    ['too long text', eventMessage({ content: { text: 'x'.repeat(501) } })],
    [
      'a wrong producer',
      JSON.stringify({ ...JSON.parse(eventMessage()), producer: 'market-data' }),
    ],
  ])('rejects %s', (_name, value) => {
    expect(() => parser.parse(value)).toThrow(MalformedMessageError);
  });
});
