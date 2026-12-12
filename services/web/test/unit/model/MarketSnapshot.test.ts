import { describe, expect, it } from 'vitest';
import { Candle } from '../../../src/domain/Candle';
import { MarkerAppearance } from '../../../src/domain/MarkerAppearance';
import { MarketSnapshot } from '../../../src/domain/MarketSnapshot';
import { PlacedMarker } from '../../../src/domain/PlacedMarker';
import { StrategyEvent } from '../../../src/domain/StrategyEvent';
import { Fixtures } from '../../support/fixtures';

const candle = (openTime: string, sequence: number, close = '1.08550'): Candle =>
  new Candle(Fixtures.candle({ open_time: openTime, sequence, close }));

const marker = (
  id: string,
  eventTime: string,
  candleTime: string,
  text: string,
  type = 'MARKER',
  appearance = MarkerAppearance.marker('above', null),
): PlacedMarker =>
  new PlacedMarker(
    new StrategyEvent(
      Fixtures.event({ event_id: id, event_time: eventTime, content: { text }, type }),
    ),
    candleTime,
    Date.parse(candleTime),
    appearance,
    `label ${text}`,
    `tip ${text}`,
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
    expect(snapshot.markerTexts()).toBe('');
    expect(snapshot.markerTimeframes()).toBe('');
    expect(snapshot.markerTypes()).toBe('');
    expect(snapshot.markerSides()).toBe('');
    expect(snapshot.markerColours()).toBe('');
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
    expect(snapshot.markerLabels()).toBe('label candle 5,label candle 10');
    expect(snapshot.markerTexts()).toBe('candle 5,candle 10');
    expect(snapshot.markerTimeframes()).toBe('H1,H1');
  });
});

describe('MarketSnapshot, event types and sides', () => {
  it('lists the type and the side of every drawn event in marker order', () => {
    const snapshot = new MarketSnapshot(
      [],
      [
        marker(
          'a',
          '2026-01-05T00:05:00Z',
          '2026-01-05T00:05:00Z',
          'a',
          'BUY',
          MarkerAppearance.BUY,
        ),
        marker(
          'b',
          '2026-01-05T00:10:00Z',
          '2026-01-05T00:10:00Z',
          'b',
          'SELL',
          MarkerAppearance.SELL,
        ),
        marker(
          'c',
          '2026-01-05T00:15:00Z',
          '2026-01-05T00:15:00Z',
          'c',
          'MESSAGE',
          MarkerAppearance.MESSAGE,
        ),
        marker('d', '2026-01-05T00:20:00Z', '2026-01-05T00:20:00Z', 'd'),
      ],
    );

    expect(snapshot.markerTypes()).toBe('BUY,SELL,MESSAGE,MARKER');
    expect(snapshot.markerSides()).toBe('below,above,above,above');
    expect(snapshot.markerColours()).toBe('#22c55e,#ef4444,#94a3b8,#94a3b8');
    expect(snapshot.markerTooltips()).toBe('tip a | tip b | tip c | tip d');
  });
});
