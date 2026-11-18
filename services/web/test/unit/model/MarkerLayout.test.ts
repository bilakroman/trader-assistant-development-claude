import { describe, expect, it } from 'vitest';
import { Candle } from '../../../src/domain/Candle';
import { CandleSeries } from '../../../src/domain/CandleSeries';
import { MarkerLayout } from '../../../src/domain/MarkerLayout';
import { StrategyEvent } from '../../../src/domain/StrategyEvent';
import { Timeframe } from '../../../src/domain/Timeframe';
import { Fixtures } from '../../support/fixtures';

const layout = new MarkerLayout();

const seriesOf = (timeframe: Timeframe, start: string, count: number): CandleSeries => {
  const series = new CandleSeries('EURUSD', timeframe.name);
  series.applyAll(
    Fixtures.candles(timeframe.name, start, count).map((record) => new Candle(record)),
  );
  return series;
};

const eventAt = (id: string, eventTime: string, text = id): StrategyEvent =>
  new StrategyEvent(Fixtures.event({ event_id: id, event_time: eventTime, content: { text } }));

const placedOn = (chart: Timeframe, eventTime: string): readonly string[] =>
  layout
    .place([eventAt('a', eventTime)], seriesOf(chart, '2026-01-05T00:00:00Z', 200), chart)
    .map((placed) => placed.candleOpenTime);

describe('MarkerLayout, run timeframe -> chart timeframe (ws-protocol.md)', () => {
  // Strategy events carry the open_time of the run's candle: here an M5 candle (run on M5).
  const eventTime = '2026-01-05T00:35:00Z';

  it('same timeframe (M5 -> M5): the run candle itself', () => {
    expect(placedOn(Timeframe.M5, eventTime)).toEqual(['2026-01-05T00:35:00Z']);
  });

  it('coarser chart (M5 -> M15): the candle that contains the run candle', () => {
    expect(placedOn(Timeframe.M15, eventTime)).toEqual(['2026-01-05T00:30:00Z']);
  });

  it('finer chart (M5 -> M1): the candle that starts at event_time', () => {
    expect(placedOn(Timeframe.M1, eventTime)).toEqual(['2026-01-05T00:35:00Z']);
  });

  it('M1 run -> M5 chart: the candle that contains the run candle', () => {
    expect(placedOn(Timeframe.M5, '2026-01-05T00:37:00Z')).toEqual(['2026-01-05T00:35:00Z']);
  });

  it('M1 run -> M15 chart: the candle that contains the run candle', () => {
    expect(placedOn(Timeframe.M15, '2026-01-05T00:44:00Z')).toEqual(['2026-01-05T00:30:00Z']);
  });

  it('M1 run -> M1 chart: the run candle itself', () => {
    expect(placedOn(Timeframe.M1, '2026-01-05T00:44:00Z')).toEqual(['2026-01-05T00:44:00Z']);
  });

  it('M15 run -> M15 chart: the run candle itself', () => {
    expect(placedOn(Timeframe.M15, '2026-01-05T00:45:00Z')).toEqual(['2026-01-05T00:45:00Z']);
  });

  it('draws several markers on one candle, each with its own label', () => {
    const series = seriesOf(Timeframe.M15, '2026-01-05T00:00:00Z', 10);

    const placed = layout.place(
      [
        eventAt('a', '2026-01-05T00:00:00Z', 'candle 5'),
        eventAt('b', '2026-01-05T00:05:00Z', 'candle 10'),
        eventAt('c', '2026-01-05T00:10:00Z', 'candle 15'),
      ],
      series,
      Timeframe.M15,
    );

    expect(placed.map((marker) => marker.candleOpenTime)).toEqual([
      '2026-01-05T00:00:00Z',
      '2026-01-05T00:00:00Z',
      '2026-01-05T00:00:00Z',
    ]);
    expect(placed.map((marker) => marker.label)).toEqual(['candle 5', 'candle 10', 'candle 15']);
    expect(new Set(placed.map((marker) => marker.id)).size).toBe(3);
  });

  it('leaves out a marker whose candle is not loaded and draws it once it is', () => {
    const series = seriesOf(Timeframe.M5, '2026-01-05T01:00:00Z', 3);
    const event = eventAt('a', '2026-01-05T00:35:00Z');

    expect(layout.place([event], series, Timeframe.M5)).toHaveLength(0);

    series.apply(
      new Candle(Fixtures.candle({ timeframe: 'M5', open_time: '2026-01-05T00:35:00Z' })),
    );

    expect(layout.place([event], series, Timeframe.M5)).toHaveLength(1);
  });
});
