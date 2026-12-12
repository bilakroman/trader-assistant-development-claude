import { describe, expect, it } from 'vitest';
import { Candle } from '../../../src/domain/Candle';
import { CandleSeries } from '../../../src/domain/CandleSeries';
import { MarkerLayout } from '../../../src/domain/MarkerLayout';
import { MarketSnapshot } from '../../../src/domain/MarketSnapshot';
import { StrategyEvent } from '../../../src/domain/StrategyEvent';
import { Timeframe } from '../../../src/domain/Timeframe';
import { MarkerDrawing } from '../../../src/ui/chart/MarkerDrawing';
import { Fixtures } from '../../support/fixtures';

const OPEN_TIME = '2026-01-05T00:00:00Z';
const TIME = Date.parse(OPEN_TIME) / 1000;

const snapshotOf = (...events: Record<string, unknown>[]): MarketSnapshot => {
  const series = new CandleSeries('EURUSD', 'M5');
  series.applyAll([
    new Candle(Fixtures.candle({ timeframe: 'M5', open_time: OPEN_TIME, close: '1.09000' })),
  ]);
  const markers = new MarkerLayout().place(
    events.map(
      (details, index) =>
        new StrategyEvent(
          Fixtures.event({
            event_id: `e${String(index)}`,
            event_time: OPEN_TIME,
            content: { text: `text ${String(index)}` },
            details: { instrument: 'EURUSD', ...details },
          }),
        ),
    ),
    series,
    Timeframe.M5,
  );
  return new MarketSnapshot(series.candles(), markers);
};

describe('MarkerDrawing', () => {
  it('draws a MARKER above or below as its label alone, in its colour', () => {
    const drawing = new MarkerDrawing(
      snapshotOf(
        { marker_symbol: 'S', marker_color: '#111111' },
        { marker_position: 'below', marker_text: 'short' },
      ),
    );

    expect(
      drawing
        .seriesMarkers()
        .map(({ position, size, color, text }) => [position, size, color, text]),
    ).toEqual([
      ['aboveBar', 0, '#111111', 'S'],
      ['belowBar', 0, '#94a3b8', 'short'],
    ]);
    expect(drawing.centreLabels()).toEqual([]);
  });

  it('draws a centre marker halfway between open and close of its candle', () => {
    const snapshot = snapshotOf({ marker_position: 'center', marker_symbol: 'C' });
    const [candle] = snapshot.candles;
    const drawing = new MarkerDrawing(snapshot);

    expect(drawing.seriesMarkers()).toEqual([]);
    expect(drawing.centreLabels()).toEqual([
      {
        time: TIME,
        price: (Number(candle?.open) + 1.09) / 2,
        text: 'C',
        colour: '#94a3b8',
      },
    ]);
  });

  it('lists the lines of every marker of a candle, group members on their own lines', () => {
    const drawing = new MarkerDrawing(
      snapshotOf({ marker_group: 'g' }, { marker_group: 'g' }, { marker_position: 'center' }),
    );

    expect([...drawing.tooltips()]).toEqual([[TIME, 'text 0\ntext 1\ntext 2']]);
  });
});
