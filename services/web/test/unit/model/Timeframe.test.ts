import { describe, expect, it } from 'vitest';
import { InvalidModelError } from '../../../src/domain/errors';
import { Timeframe } from '../../../src/domain/Timeframe';

describe('Timeframe', () => {
  it('parses the five chart names in switcher order', () => {
    expect(Timeframe.all().map((timeframe) => Timeframe.parse(timeframe.name))).toEqual([
      Timeframe.M1,
      Timeframe.M3,
      Timeframe.M5,
      Timeframe.M15,
      Timeframe.H1,
    ]);
  });

  it('rejects a name the contract does not define', () => {
    expect(() => Timeframe.parse('H4')).toThrow(InvalidModelError);
  });

  it('rounds an instant down to the open time of its candle', () => {
    const instant = Date.parse('2026-01-05T00:07:30Z');

    expect(new Date(Timeframe.M1.candleOpenMs(instant)).toISOString()).toBe(
      '2026-01-05T00:07:00.000Z',
    );
    expect(new Date(Timeframe.M5.candleOpenMs(instant)).toISOString()).toBe(
      '2026-01-05T00:05:00.000Z',
    );
    expect(new Date(Timeframe.M15.candleOpenMs(instant)).toISOString()).toBe(
      '2026-01-05T00:00:00.000Z',
    );
  });

  it('rounds an M5 event time at 10:05 down to the M3 candle of 10:03', () => {
    const instant = Date.parse('2026-01-05T10:05:00Z');

    expect(new Date(Timeframe.M3.candleOpenMs(instant)).toISOString()).toBe(
      '2026-01-05T10:03:00.000Z',
    );
  });

  it('keeps the M3 grid aligned to the UTC minute divisible by three', () => {
    const instant = Date.parse('2026-01-05T10:06:00Z');

    expect(Timeframe.M3.candleOpenMs(instant)).toBe(instant);
    expect(new Date(Timeframe.M3.candleOpenMs(instant - 1)).toISOString()).toBe(
      '2026-01-05T10:03:00.000Z',
    );
  });

  it('rounds an instant down to the full hour for H1', () => {
    const instant = Date.parse('2026-01-05T07:59:59Z');

    expect(new Date(Timeframe.H1.candleOpenMs(instant)).toISOString()).toBe(
      '2026-01-05T07:00:00.000Z',
    );
  });

  it('keeps an instant that is an open time', () => {
    const instant = Date.parse('2026-01-05T00:15:00Z');

    expect(Timeframe.M15.candleOpenMs(instant)).toBe(instant);
  });

  it('compares by name', () => {
    expect(Timeframe.M5.equals(Timeframe.parse('M5'))).toBe(true);
    expect(Timeframe.M5.equals(Timeframe.M1)).toBe(false);
  });
});

describe('Timeframe.isKnown', () => {
  it.each([
    ['M1', true],
    ['H1', true],
    ['H4', false],
    ['m5', false],
  ])('knows %s: %s', (name, expected) => {
    expect(Timeframe.isKnown(name)).toBe(expected);
  });
});
