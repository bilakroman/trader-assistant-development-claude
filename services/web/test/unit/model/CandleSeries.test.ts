import { describe, expect, it } from 'vitest';
import { Candle } from '../../../src/domain/Candle';
import { CandleSeries } from '../../../src/domain/CandleSeries';
import { Fixtures } from '../../support/fixtures';

const candleAt = (openTime: string, sequence: number, close = '1.08550'): Candle =>
  new Candle(Fixtures.candle({ open_time: openTime, sequence, close }));

describe('CandleSeries', () => {
  it('keeps the version with the higher sequence', () => {
    const series = new CandleSeries('EURUSD', 'M1');
    series.apply(candleAt('2026-01-05T00:00:00Z', 1, '1.08550'));

    const changed = series.apply(candleAt('2026-01-05T00:00:00Z', 2, '1.08600'));

    expect(changed).toBe(true);
    expect(series.candles()[0]?.close).toBe('1.08600');
  });

  it('ignores a version with an equal sequence', () => {
    const series = new CandleSeries('EURUSD', 'M1');
    series.apply(candleAt('2026-01-05T00:00:00Z', 2, '1.08550'));

    const changed = series.apply(candleAt('2026-01-05T00:00:00Z', 2, '1.09999'));

    expect(changed).toBe(false);
    expect(series.candles()[0]?.close).toBe('1.08550');
  });

  it('ignores a version with a lower sequence', () => {
    const series = new CandleSeries('EURUSD', 'M1');
    series.apply(candleAt('2026-01-05T00:00:00Z', 5, '1.08550'));

    const changed = series.apply(candleAt('2026-01-05T00:00:00Z', 4, '1.09999'));

    expect(changed).toBe(false);
    expect(series.candles()[0]?.close).toBe('1.08550');
  });

  it('orders candles by open_time whatever the order of arrival', () => {
    const series = new CandleSeries('EURUSD', 'M1');
    series.applyAll([
      candleAt('2026-01-05T00:02:00Z', 3),
      candleAt('2026-01-05T00:00:00Z', 1),
      candleAt('2026-01-05T00:01:00Z', 2),
    ]);

    expect(series.candles().map((candle) => candle.openTime)).toEqual([
      '2026-01-05T00:00:00Z',
      '2026-01-05T00:01:00Z',
      '2026-01-05T00:02:00Z',
    ]);
  });

  it('ignores candles of another instrument or timeframe', () => {
    const series = new CandleSeries('EURUSD', 'M1');

    const changed = series.apply(new Candle(Fixtures.candle({ timeframe: 'M5' })));

    expect(changed).toBe(false);
    expect(series.size).toBe(0);
  });

  it('applyAll reports whether anything changed', () => {
    const series = new CandleSeries('EURUSD', 'M1');
    const candle = candleAt('2026-01-05T00:00:00Z', 1);

    expect(series.applyAll([candle])).toBe(true);
    expect(series.applyAll([candle])).toBe(false);
  });

  it('tells whether a candle opens at a given time', () => {
    const series = new CandleSeries('EURUSD', 'M1');
    series.apply(candleAt('2026-01-05T00:00:00Z', 1));

    expect(series.hasOpenTime(Date.parse('2026-01-05T00:00:00Z'))).toBe(true);
    expect(series.hasOpenTime(Date.parse('2026-01-05T00:01:00Z'))).toBe(false);
  });
});

describe('CandleSeries reset', () => {
  it('drops every candle', () => {
    const series = new CandleSeries('EURUSD', 'M1');
    series.apply(candleAt('2026-01-05T00:00:00Z', 1));

    series.reset();

    expect(series.size).toBe(0);
  });

  it('accepts the versions of a lower sequence after a reset', () => {
    const series = new CandleSeries('EURUSD', 'M1');
    series.apply(candleAt('2026-01-05T00:00:00Z', 5));
    series.reset();

    expect(series.apply(candleAt('2026-01-05T00:00:00Z', 1))).toBe(true);
  });

  it('follows another timeframe when given one', () => {
    const series = new CandleSeries('EURUSD', 'M1');
    series.reset('M5');

    const m5 = new Candle(Fixtures.candle({ timeframe: 'M5' }));

    expect(series.apply(m5)).toBe(true);
    expect(series.apply(candleAt('2026-01-05T00:01:00Z', 1))).toBe(false);
  });

  it('finds the candle that opens at a time', () => {
    const series = new CandleSeries('EURUSD', 'M1');
    series.apply(candleAt('2026-01-05T00:00:00Z', 1));

    expect(series.candleOpeningAt(Date.parse('2026-01-05T00:00:00Z'))?.sequence).toBe(1);
    expect(series.candleOpeningAt(Date.parse('2026-01-05T00:01:00Z'))).toBeUndefined();
  });
});

describe('CandleSeries, rewind of the replay', () => {
  const series = () => {
    const created = new CandleSeries('EURUSD', 'M1');
    created.apply(candleAt('2026-01-05T00:00:00Z', 1));
    created.apply(candleAt('2026-01-05T00:01:00Z', 2));
    created.apply(candleAt('2026-01-05T00:02:00Z', 3));
    return created;
  };

  it('is a rewind when a new candle opens before the latest drawn one', () => {
    expect(series().isRewoundBy(candleAt('2026-01-05T00:00:00Z', 4))).toBe(true);
  });

  it('is no rewind for an update of the latest candle', () => {
    expect(series().isRewoundBy(candleAt('2026-01-05T00:02:00Z', 4))).toBe(false);
  });

  it('is no rewind for the next candle', () => {
    expect(series().isRewoundBy(candleAt('2026-01-05T00:03:00Z', 4))).toBe(false);
  });

  it('is no rewind for a late copy of an older version, whose sequence is not new', () => {
    expect(series().isRewoundBy(candleAt('2026-01-05T00:01:00Z', 2))).toBe(false);
    expect(series().isRewoundBy(candleAt('2026-01-05T00:00:00Z', 1))).toBe(false);
  });

  it('is no rewind in an empty series', () => {
    expect(new CandleSeries('EURUSD', 'M1').isRewoundBy(candleAt('2026-01-05T00:00:00Z', 9))).toBe(
      false,
    );
  });

  it('is no rewind for another stream', () => {
    const other = new Candle(
      Fixtures.candle({ timeframe: 'M5', open_time: '2026-01-05T00:00:00Z', sequence: 9 }),
    );

    expect(series().isRewoundBy(other)).toBe(false);
  });

  it('forgets what it drew when reset', () => {
    const drawn = series();

    drawn.reset();

    expect(drawn.isRewoundBy(candleAt('2026-01-05T00:00:00Z', 4))).toBe(false);
  });
});
