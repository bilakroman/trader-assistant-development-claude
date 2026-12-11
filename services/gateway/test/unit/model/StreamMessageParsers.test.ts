import { MalformedMessageError } from '../../../src/domain/errors';
import { RunVersions } from '../../../src/domain/RunVersions';
import {
  CandleMessageParser,
  RunMessageParser,
  StrategyEventMessageParser,
} from '../../../src/domain/StreamMessageParsers';
import {
  CANDLE_PAYLOAD,
  EVENT_PAYLOAD,
  RUN_PAYLOAD,
  candleMessage,
  eventMessage,
  runMessage,
} from '../support/fixtures';

describe('CandleMessageParser', () => {
  const parser = new CandleMessageParser();

  it('routes a candle by instrument and timeframe and passes the payload on unchanged', () => {
    const message = parser.parse(candleMessage());

    expect(message.subscription?.key()).toBe('candles:EURUSD:M1');
    expect(JSON.parse(message.frame)).toEqual({ type: 'candle', payload: CANDLE_PAYLOAD });
  });

  it('routes an M3 candle to the M3 subscription', () => {
    const message = parser.parse(candleMessage({ payload: { timeframe: 'M3' } }, 'candle.closed'));

    expect(message.subscription?.key()).toBe('candles:EURUSD:M3');
  });

  it('rejects a candle of a timeframe the contract does not know', () => {
    expect(() => parser.parse(candleMessage({ payload: { timeframe: 'M2' } }))).toThrow(
      MalformedMessageError,
    );
  });

  it('accepts a closed candle', () => {
    expect(() => parser.parse(candleMessage({}, 'candle.closed'))).not.toThrow();
  });

  it.each(['synthetic', 'provider', 'histdata'])(
    'accepts the source %s of the contract',
    (source) => {
      expect(() => parser.parse(candleMessage({ payload: { source } }))).not.toThrow();
    },
  );

  it('rejects a source the contract does not know', () => {
    expect(() => parser.parse(candleMessage({ payload: { source: 'csv' } }))).toThrow(
      MalformedMessageError,
    );
  });

  it('accepts a failed run that lost its data to a replay restart', () => {
    const payload = {
      state: 'failed',
      state_reason: 'data_rewound',
      stopped_at: '2026-11-20T10:05:00Z',
    };

    expect(() => new RunMessageParser(new RunVersions()).parse(runMessage(payload))).not.toThrow();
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

  it('routes an event by details.instrument', () => {
    const message = parser.parse(eventMessage());

    expect(message.subscription?.key()).toBe('strategy_events:EURUSD');
    expect(JSON.parse(message.frame)).toEqual({ type: 'strategy_event', payload: EVENT_PAYLOAD });
  });

  it('passes on an unknown event type and unknown details', () => {
    const message = parser.parse(
      eventMessage({
        type: 'FUTURE',
        details: { instrument: 'EURUSD', timeframe: 'M1', extra: [1] },
      }),
    );

    expect(message.subscription?.key()).toBe('strategy_events:EURUSD');
    expect(message.frame).toContain('"extra":[1]');
  });

  it.each(['M1', 'M3', 'M5', 'H1'])(
    'routes an event of timeframe %s to the instrument',
    (timeframe) => {
      const message = parser.parse(
        eventMessage({ details: { ...EVENT_PAYLOAD.details, timeframe } }),
      );

      expect(message.subscription?.key()).toBe('strategy_events:EURUSD');
    },
  );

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

describe('RunMessageParser', () => {
  it('routes a run state change to the runs channel and passes the payload on unchanged', () => {
    const message = new RunMessageParser(new RunVersions()).parse(runMessage());

    expect(message.subscription?.key()).toBe('runs');
    expect(message.type).toBe('run');
    expect(JSON.parse(message.frame)).toEqual({ type: 'run', payload: RUN_PAYLOAD });
  });

  it('accepts a run on M3 and rejects a run on a timeframe the contract does not know', () => {
    const parser = new RunMessageParser(new RunVersions());

    expect(parser.parse(runMessage({ timeframe: 'M3' })).subscription?.key()).toBe('runs');
    expect(() => parser.parse(runMessage({ timeframe: 'M2', state_version: 2 }))).toThrow(
      MalformedMessageError,
    );
  });

  it('drops an older or repeated state_version of the same run and keeps a newer one', () => {
    const parser = new RunMessageParser(new RunVersions());

    expect(parser.parse(runMessage({ state_version: 3 })).subscription).toBeDefined();
    expect(parser.parse(runMessage({ state_version: 2 })).subscription).toBeUndefined();
    expect(parser.parse(runMessage({ state_version: 3 })).subscription).toBeUndefined();
    expect(parser.parse(runMessage({ state_version: 4 })).subscription).toBeDefined();
  });

  it('keeps the versions of different runs apart', () => {
    const parser = new RunMessageParser(new RunVersions());

    parser.parse(runMessage({ state_version: 5 }));

    expect(
      parser.parse(runMessage({ run_id: '0b7e3a8c-1d6e-4c0e-8f53-2a0f9c1d4e77', state_version: 1 }))
        .subscription,
    ).toBeDefined();
  });

  it('accepts a stopped run with a reason and a stop time', () => {
    const payload = {
      state: 'stopped',
      state_reason: 'user_request',
      stopped_at: '2026-11-20T10:05:00Z',
    };

    expect(() => new RunMessageParser(new RunVersions()).parse(runMessage(payload))).not.toThrow();
  });

  it.each([
    ['not JSON', 'oops'],
    ['an unknown type', runMessage().replace('run.state_changed', 'run.deleted')],
    ['a wrong producer', runMessage().replace('strategy-management', 'x')],
    ['an unknown state', runMessage({ state: 'sleeping' })],
    ['an unknown reason', runMessage({ state_reason: 'boredom' })],
    ['an unknown mode', runMessage({ mode: 'paper' })],
    ['a bad run_id', runMessage({ run_id: 'run-1' })],
    ['a bad strategy_id', runMessage({ strategy_id: 'Every Fifth' })],
    ['a state_version of zero', runMessage({ state_version: 0 })],
    ['a bad created_at', runMessage({ created_at: 'yesterday' })],
    ['a bad stopped_at', runMessage({ stopped_at: 'yesterday' })],
    ['a bad timeframe', runMessage({ timeframe: 'H4' })],
  ])('rejects %s', (_name, value) => {
    expect(() => new RunMessageParser(new RunVersions()).parse(value)).toThrow(
      MalformedMessageError,
    );
  });
});
