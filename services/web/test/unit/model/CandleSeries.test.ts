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
