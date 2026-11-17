import { describe, expect, it } from 'vitest';
import { Candle } from '../../../src/domain/Candle';
import { MarketSnapshot } from '../../../src/domain/MarketSnapshot';
import { PlacedMarker } from '../../../src/domain/PlacedMarker';
import { StrategyEvent } from '../../../src/domain/StrategyEvent';
import { Fixtures } from '../../support/fixtures';

const candle = (openTime: string, sequence: number, close = '1.08550'): Candle =>
  new Candle(Fixtures.candle({ open_time: openTime, sequence, close }));

const marker = (id: string, eventTime: string, candleTime: string, text: string): PlacedMarker =>
  new PlacedMarker(
    new StrategyEvent(
      Fixtures.event({ event_id: id, event_time: eventTime, content: { text } }),
    ),
    candleTime,
    Date.parse(candleTime),
  );

describe('MarketSnapshot', () => {
  it('is empty before any data arrived', () => {
    const snapshot = MarketSnapshot.empty();

    expect(snapshot.candleCount).toBe(0);
    expect(snapshot.markerCount).toBe(0);
    expect(snapshot.lastOpenTime()).toBe('');
    expect(snapshot.lastClose()).toBe('');
    expect(snapshot.isSynthetic()).toBe(false);
    expect(snapshot.markerTimes()).toBe('');
    expect(snapshot.markerCandleTimes()).toBe('');
    expect(snapshot.markerLabels()).toBe('');
  });

  it('describes the last candle', () => {
    const snapshot = new MarketSnapshot(
      [candle('2026-01-05T00:00:00Z', 1), candle('2026-01-05T00:01:00Z', 2, '1.09000')],
      [],
    );

    expect(snapshot.candleCount).toBe(2);
    expect(snapshot.lastOpenTime()).toBe('2026-01-05T00:01:00Z');
    expect(snapshot.lastClose()).toBe('1.09000');
    expect(snapshot.isSynthetic()).toBe(true);
  });

  it('lists event times, candle times and labels in marker order', () => {
    const snapshot = new MarketSnapshot(
      [],
      [
        marker('a', '2026-01-05T00:05:00Z', '2026-01-05T00:00:00Z', 'candle 5'),
        marker('b', '2026-01-05T00:10:00Z', '2026-01-05T00:00:00Z', 'candle 10'),
      ],
    );

    expect(snapshot.markerCount).toBe(2);
    expect(snapshot.markerTimes()).toBe('2026-01-05T00:05:00Z,2026-01-05T00:10:00Z');
    expect(snapshot.markerCandleTimes()).toBe('2026-01-05T00:00:00Z,2026-01-05T00:00:00Z');
    expect(snapshot.markerLabels()).toBe('candle 5,candle 10');
  });
});
