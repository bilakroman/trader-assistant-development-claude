import { describe, expect, it } from 'vitest';
import { Candle } from '../../../src/domain/Candle';
import { CandleSeries } from '../../../src/domain/CandleSeries';
import { MarkerAppearance } from '../../../src/domain/MarkerAppearance';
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

  it('M5 run -> M3 chart (not nested): an event at 10:05 sits on the M3 candle of 10:03', () => {
    const series = seriesOf(Timeframe.M3, '2026-01-05T09:57:00Z', 10);

    const placed = layout.place([eventAt('a', '2026-01-05T10:05:00Z')], series, Timeframe.M3);

    expect(placed.map((marker) => marker.candleOpenTime)).toEqual(['2026-01-05T10:03:00Z']);
  });

  it('M1 run -> M3 chart: the candle that contains the run candle', () => {
    expect(placedOn(Timeframe.M3, '2026-01-05T00:04:00Z')).toEqual(['2026-01-05T00:03:00Z']);
  });

  it('H1 run -> M3 chart: an event at the hour sits on the M3 candle that starts at the hour', () => {
    expect(placedOn(Timeframe.M3, '2026-01-05T01:00:00Z')).toEqual(['2026-01-05T01:00:00Z']);
  });

  it('H1 run -> H1 chart: the run candle itself', () => {
    expect(placedOn(Timeframe.H1, '2026-01-05T01:00:00Z')).toEqual(['2026-01-05T01:00:00Z']);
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
    expect(placed.map((marker) => marker.label)).toEqual([
      'candle 5 (M5)',
      'candle 10 (M5)',
      'candle 15 (M5)',
    ]);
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

const eventOfType = (
  type: string,
  details: Record<string, unknown> = {},
  text = type.toLowerCase(),
): StrategyEvent =>
  new StrategyEvent(
    Fixtures.event({
      event_id: `id-${type}`,
      type,
      event_time: '2026-01-05T00:00:00Z',
      content: { text },
      details: { instrument: 'EURUSD', timeframe: 'M5', ...details },
    }),
  );

const placedOfType = (type: string, details: Record<string, unknown> = {}) => {
  const placed = layout.place(
    [eventOfType(type, details)],
    seriesOf(Timeframe.M5, '2026-01-05T00:00:00Z', 10),
    Timeframe.M5,
  );
  const marker = placed[0];
  if (marker === undefined) {
    throw new Error('the event was not placed');
  }
  return marker;
};

describe('MarkerLayout, drawing by event type (ws-protocol.md, "Event types")', () => {
  it('BUY: green arrow pointing up below the candle', () => {
    expect(placedOfType('BUY').appearance).toBe(MarkerAppearance.BUY);
    expect(placedOfType('BUY').appearance).toMatchObject({
      side: 'below',
      shape: 'arrowUp',
      colour: 'green',
    });
  });

  it('SELL: red arrow pointing down above the candle', () => {
    expect(placedOfType('SELL').appearance).toMatchObject({
      side: 'above',
      shape: 'arrowDown',
      colour: 'red',
    });
  });

  it('MARKER: neutral circle above the candle', () => {
    expect(placedOfType('MARKER').appearance).toMatchObject({
      side: 'above',
      shape: 'circle',
      colour: 'neutral',
    });
  });

  it('MESSAGE: neutral speech bubble above the candle', () => {
    expect(placedOfType('MESSAGE').appearance).toMatchObject({
      side: 'above',
      shape: 'bubble',
      colour: 'neutral',
    });
  });

  it('an unknown type is a neutral circle above the candle and is never dropped', () => {
    const marker = placedOfType('FUTURE_TYPE');

    expect(marker.appearance).toMatchObject({ side: 'above', shape: 'circle', colour: 'neutral' });
    expect(marker.label).toBe('future_type (M5)');
  });

  it('an unknown type named like an object property is still an unknown type', () => {
    expect(placedOfType('constructor').appearance).toBe(MarkerAppearance.UNKNOWN);
  });

  it('the label of every type is content.text and the timeframe of the event', () => {
    for (const type of ['BUY', 'SELL', 'MARKER', 'MESSAGE', 'OTHER']) {
      expect(placedOfType(type).label).toBe(`${type.toLowerCase()} (M5)`);
    }
  });

  it.each([
    [Timeframe.M1, '2026-01-05T00:00:00Z', 'BUY', 'below'],
    [Timeframe.M5, '2026-01-05T00:00:00Z', 'SELL', 'above'],
    [Timeframe.M15, '2026-01-05T00:00:00Z', 'MESSAGE', 'above'],
    [Timeframe.H1, '2026-01-05T00:00:00Z', 'MARKER', 'above'],
  ])(
    '%s: the same rule, the event sits on the candle containing event_time',
    (chart, start, type, side) => {
      const placed = layout.place([eventOfType(type)], seriesOf(chart, start, 5), chart);

      expect(placed.map((marker) => marker.candleOpenTime)).toEqual([start]);
      expect(placed[0]?.appearance.side).toBe(side);
    },
  );

  it('H1 chart: an M5 event of the hour is drawn on the candle of that hour', () => {
    const event = eventAt('a', '2026-01-05T03:35:00Z');

    const placed = layout.place(
      [event],
      seriesOf(Timeframe.H1, '2026-01-05T00:00:00Z', 6),
      Timeframe.H1,
    );

    expect(placed.map((marker) => marker.candleOpenTime)).toEqual(['2026-01-05T03:00:00Z']);
  });

  it('H1 chart: an event inside a gap, where no candle exists, is kept back and not moved', () => {
    const series = new CandleSeries('EURUSD', 'H1');
    series.applyAll(
      [
        Fixtures.candle({ timeframe: 'H1', open_time: '2026-01-05T00:00:00Z', sequence: 1 }),
        Fixtures.candle({ timeframe: 'H1', open_time: '2026-01-05T05:00:00Z', sequence: 2 }),
      ].map((record) => new Candle(record)),
    );

    const placed = layout.place([eventAt('a', '2026-01-05T03:35:00Z')], series, Timeframe.H1);

    expect(placed).toHaveLength(0);
  });

  it('keeps events of different types on one candle separate, in the given order', () => {
    const series = seriesOf(Timeframe.M15, '2026-01-05T00:00:00Z', 4);

    const placed = layout.place(
      [eventOfType('BUY'), eventOfType('MESSAGE'), eventOfType('SELL'), eventOfType('MARKER')],
      series,
      Timeframe.M15,
    );

    expect(placed.map((marker) => marker.type)).toEqual(['BUY', 'MESSAGE', 'SELL', 'MARKER']);
    expect(placed.map((marker) => marker.appearance.side)).toEqual([
      'below',
      'above',
      'above',
      'above',
    ]);
    expect(new Set(placed.map((marker) => marker.candleOpenTime)).size).toBe(1);
  });
});

describe('MarkerLayout, tooltip text', () => {
  it('BUY lists price, stop_loss and take_profit when present', () => {
    const marker = placedOfType('BUY', {
      price: '1.08500',
      stop_loss: '1.08400',
      take_profit: '1.08700',
    });

    expect(marker.tooltip).toBe(
      'buy (M5), price: 1.08500, stop_loss: 1.08400, take_profit: 1.08700',
    );
  });

  it('SELL lists only the prices that are present', () => {
    expect(placedOfType('SELL', { price: '1.08500' }).tooltip).toBe('sell (M5), price: 1.08500');
  });

  it('BUY without any price shows the text alone', () => {
    expect(placedOfType('BUY').tooltip).toBe('buy (M5)');
  });

  it('MESSAGE shows its full text', () => {
    const text = 'H1 closed up, the direction is long and the run goes on';
    const message = eventOfType('MESSAGE', {}, text);

    const placed = layout.place(
      [message],
      seriesOf(Timeframe.M5, '2026-01-05T00:00:00Z', 3),
      Timeframe.M5,
    );

    expect(placed[0]?.tooltip).toBe(`${text} (M5)`);
  });

  it('MARKER and an unknown type show the text and no prices', () => {
    expect(placedOfType('MARKER', { price: '1.1' }).tooltip).toBe('marker (M5)');
    expect(placedOfType('OTHER', { price: '1.1' }).tooltip).toBe('other (M5)');
  });
});
