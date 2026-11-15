import { describe, expect, it } from 'vitest';
import { Candle } from '../../../src/domain/Candle';
import { CandleSeries } from '../../../src/domain/CandleSeries';
import { EventLog } from '../../../src/domain/EventLog';
import { StrategyEvent } from '../../../src/domain/StrategyEvent';
import { Fixtures } from '../../support/fixtures';

const eventAt = (id: string, time: string, type = 'MARKER'): StrategyEvent =>
  new StrategyEvent(Fixtures.event({ event_id: id, event_time: time, type }));

const seriesWith = (...openTimes: string[]): CandleSeries => {
  const series = new CandleSeries('EURUSD', 'M1');
  openTimes.forEach((openTime, index) => {
    series.apply(new Candle(Fixtures.candle({ open_time: openTime, sequence: index + 1 })));
  });
  return series;
};

describe('EventLog', () => {
  it('deduplicates events by event_id', () => {
    const log = new EventLog();

    expect(log.add(eventAt('a', '2026-01-05T00:00:00Z'))).toBe(true);
    expect(log.add(eventAt('a', '2026-01-05T00:00:00Z'))).toBe(false);
    expect(log.size).toBe(1);
  });

  it('keeps events of types that are not drawn', () => {
    const log = new EventLog();
    log.add(eventAt('a', '2026-01-05T00:00:00Z', 'MESSAGE'));

    expect(log.all()).toHaveLength(1);
  });

  it('draws only MARKER events', () => {
    const log = new EventLog();
    log.add(eventAt('a', '2026-01-05T00:00:00Z', 'MESSAGE'));
    log.add(eventAt('b', '2026-01-05T00:00:00Z', 'BUY'));

    expect(log.markersOn(seriesWith('2026-01-05T00:00:00Z'))).toHaveLength(0);
  });

  it('draws a marker only on the candle whose open_time equals its event_time', () => {
    const log = new EventLog();
    log.add(eventAt('a', '2026-01-05T00:00:00Z'));
    log.add(eventAt('b', '2026-01-05T00:05:00Z'));

    const markers = log.markersOn(seriesWith('2026-01-05T00:00:00Z', '2026-01-05T00:01:00Z'));

    expect(markers.map((marker) => marker.eventId)).toEqual(['a']);
  });

  it('orders markers by event_time ascending', () => {
    const log = new EventLog();
    log.add(eventAt('late', '2026-01-05T00:05:00Z'));
    log.add(eventAt('early', '2026-01-05T00:00:00Z'));

    const markers = log.markersOn(seriesWith('2026-01-05T00:00:00Z', '2026-01-05T00:05:00Z'));

    expect(markers.map((marker) => marker.eventTime)).toEqual([
      '2026-01-05T00:00:00Z',
      '2026-01-05T00:05:00Z',
    ]);
  });
});
