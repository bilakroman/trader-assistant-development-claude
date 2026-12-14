import { describe, expect, it } from 'vitest';
import { MarkerVisibility } from '../../../src/domain/MarkerVisibility';
import { StrategyEvent } from '../../../src/domain/StrategyEvent';
import { Timeframe } from '../../../src/domain/Timeframe';
import { Fixtures } from '../../support/fixtures';

const visibility = new MarkerVisibility();

const eventOf = (timeframe: string | null): StrategyEvent =>
  new StrategyEvent(
    Fixtures.event({
      details: timeframe === null ? { instrument: 'EURUSD' } : { instrument: 'EURUSD', timeframe },
    }),
  );

describe('MarkerVisibility', () => {
  it.each(Timeframe.all().map((timeframe) => timeframe.name))(
    'draws an event without a timeframe and an H1 event on the %s chart',
    (chartName) => {
      const chart = Timeframe.parse(chartName);

      expect([
        visibility.isVisible(eventOf(null), chart),
        visibility.isVisible(eventOf('H1'), chart),
      ]).toEqual([true, true]);
    },
  );

  it.each(Timeframe.all().map((timeframe) => timeframe.name))(
    'draws an event with an unknown timeframe on the %s chart',
    (chartName) => {
      expect(visibility.isVisible(eventOf('H4'), Timeframe.parse(chartName))).toBe(true);
    },
  );

  it.each([
    ['M1', 'M1', true],
    ['M3', 'M3', true],
    ['M3', 'M5', false],
    ['M5', 'M5', true],
    ['M5', 'M3', false],
    ['M5', 'M15', false],
    ['M5', 'H1', false],
    ['M3', 'H1', false],
  ])('an %s event on the %s chart is drawn: %s', (eventTimeframe, chartName, expected) => {
    expect(visibility.isVisible(eventOf(eventTimeframe), Timeframe.parse(chartName))).toBe(
      expected,
    );
  });

  it('filters a list, keeping the order', () => {
    const events = [eventOf('M5'), eventOf('M3'), eventOf('H1'), eventOf(null)];

    const kept = visibility.filter(events, Timeframe.M3);

    expect(kept).toEqual([events[1], events[2], events[3]]);
  });
});
