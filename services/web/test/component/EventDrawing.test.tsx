// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { Timeframe } from '../../src/domain/Timeframe';
import { ConfigurationError } from '../../src/ui/ConfigurationError';
import { ScreenFixture } from '../support/ScreenFixture';

afterEach(cleanup);

const RUN = '3f2a9c1e-7b4d-4e8a-9a55-1c2d3e4f5a6b';
const DETAILS = { instrument: 'EURUSD', timeframe: 'H1' };

/** One event of every type, two events on one candle of the drawing table, an unknown type and two events on one candle. */
const addEventsOfEveryType = (screenFixture: ScreenFixture): void => {
  const { gateway } = screenFixture.harness;
  gateway.addRun({ run_id: RUN, state: 'running' });
  const events: [number, string, string, string, Record<string, unknown>][] = [
    [
      1,
      'BUY',
      '2026-01-05T00:05:00Z',
      'buy now',
      { price: '1.08500', stop_loss: '1.08400', take_profit: '1.08700' },
    ],
    [2, 'SELL', '2026-01-05T00:10:00Z', 'sell now', { price: '1.08600' }],
    [3, 'MARKER', '2026-01-05T00:15:00Z', 'candle 15', {}],
    [4, 'MESSAGE', '2026-01-05T00:20:00Z', 'the direction of H1 is long', {}],
    [5, 'SELL', '2026-01-05T00:20:00Z', 'sell again', {}],
  ];
  for (const [sequence, type, eventTime, text, details] of events) {
    gateway.addEvent({
      run_id: RUN,
      sequence,
      type,
      event_time: eventTime,
      content: { text },
      details: { ...DETAILS, ...details },
    });
  }
};

/** The schema of the gateway lists four types; a newer strategy may send another, which arrives live and must be kept. */
const openWithEveryType = async (page: ScreenFixture): Promise<void> => {
  addEventsOfEveryType(page);
  await page.open();
  await page.harness.settle();
  await page.serverSends({
    type: 'strategy_event',
    payload: {
      event_id: '0b1f3f0e-5c27-5d0e-8f55-6d1d2d6d7a06',
      run_id: RUN,
      strategy_id: 'every-fifth-candle',
      sequence: 6,
      event_time: '2026-01-05T00:25:00Z',
      type: 'FUTURE_TYPE',
      content: { text: 'something new' },
      details: DETAILS,
    },
  });
};

const EXPECTED_TYPES = 'BUY,SELL,MARKER,MESSAGE,SELL,FUTURE_TYPE';
const EXPECTED_SIDES = 'below,above,above,above,above,above';
const EXPECTED_TIMES =
  '2026-01-05T00:05:00Z,2026-01-05T00:10:00Z,2026-01-05T00:15:00Z,2026-01-05T00:20:00Z,2026-01-05T00:20:00Z,2026-01-05T00:25:00Z';

describe('Event drawing by type on every timeframe', () => {
  const candleTimes: Record<string, string> = {
    M1: EXPECTED_TIMES,
    M3: '2026-01-05T00:03:00Z,2026-01-05T00:09:00Z,2026-01-05T00:15:00Z,2026-01-05T00:18:00Z,2026-01-05T00:18:00Z,2026-01-05T00:24:00Z',
    M5: EXPECTED_TIMES,
    M15: '2026-01-05T00:00:00Z,2026-01-05T00:00:00Z,2026-01-05T00:15:00Z,2026-01-05T00:15:00Z,2026-01-05T00:15:00Z,2026-01-05T00:15:00Z',
    H1: Array.from({ length: 6 }, () => '2026-01-05T00:00:00Z').join(','),
  };

  it.each(Timeframe.all().map((timeframe) => [timeframe.name, timeframe] as const))(
    '%s: every event is drawn on its candle, with type and side, none merged or dropped',
    async (_name, timeframe) => {
      const page = new ScreenFixture();
      await openWithEveryType(page);
      if (timeframe !== Timeframe.M1) {
        await page.select(timeframe);
      }
      await page.harness.settle();

      expect(page.attribute('chart', 'data-timeframe')).toBe(timeframe.name);
      expect(page.text('marker-times')).toBe(EXPECTED_TIMES);
      expect(page.text('marker-types')).toBe(EXPECTED_TYPES);
      expect(page.text('marker-sides')).toBe(EXPECTED_SIDES);
      expect(page.text('marker-candle-times')).toBe(candleTimes[timeframe.name]);
      expect(page.text('marker-labels')).toBe(
        'buy now (H1),sell now (H1),●,the direction of H1 is long (H1),sell again (H1),something new (H1)',
      );
      expect(page.text('marker-texts')).toBe(
        'buy now,sell now,candle 15,the direction of H1 is long,sell again,something new',
      );
      expect(page.text('marker-timeframes')).toBe('H1,H1,H1,H1,H1,H1');
      expect(page.attribute('chart', 'data-marker-count')).toBe('6');
    },
  );

  it('hands the chart the shape, side and colour of each type', async () => {
    const page = new ScreenFixture();
    await openWithEveryType(page);

    expect(
      page.chart.snapshot.markers.map(({ type, appearance }) => [
        type,
        appearance.side,
        appearance.shape,
        appearance.colour,
      ]),
    ).toEqual([
      ['BUY', 'below', 'arrowUp', '#22c55e'],
      ['SELL', 'above', 'arrowDown', '#ef4444'],
      ['MARKER', 'above', 'label', '#94a3b8'],
      ['MESSAGE', 'above', 'bubble', '#94a3b8'],
      ['SELL', 'above', 'arrowDown', '#ef4444'],
      ['FUTURE_TYPE', 'above', 'circle', '#94a3b8'],
    ]);
  });

  it('gives BUY and SELL their prices and MESSAGE its full text in the tooltip', async () => {
    const page = new ScreenFixture();
    await openWithEveryType(page);

    expect(page.text('marker-tooltips')).toBe(
      [
        'buy now (H1), price: 1.08500, stop_loss: 1.08400, take_profit: 1.08700',
        'sell now (H1), price: 1.08600',
        'candle 15 (H1)',
        'the direction of H1 is long (H1)',
        'sell again (H1)',
        'something new (H1)',
      ].join(' | '),
    );
  });

  it('draws an event of any type that arrives live', async () => {
    const page = new ScreenFixture();
    page.harness.gateway.addRun({ run_id: RUN, state: 'running' });
    await page.open();
    await page.harness.settle();

    await page.serverSends({
      type: 'strategy_event',
      payload: {
        event_id: '0b1f3f0e-5c27-5d0e-8f55-6d1d2d6d7a09',
        run_id: RUN,
        strategy_id: 'demo-buy',
        sequence: 1,
        event_time: '2026-01-05T00:30:00Z',
        type: 'BUY',
        content: { text: 'go long' },
        details: { ...DETAILS, price: '1.1' },
      },
    });

    expect(page.text('marker-types')).toBe('BUY');
    expect(page.text('marker-sides')).toBe('below');
  });
});

describe('Marker actions and timeframes of one run (contract set 1.4.0)', () => {
  const ACTION_EVENTS: [number, string, string, Record<string, unknown>][] = [
    [1, 'A', '2026-01-05T00:10:00Z', { timeframe: 'H1', marker_id: 'a', marker_action: 'create' }],
    [2, 'B', '2026-01-05T00:15:00Z', { timeframe: 'M3', marker_id: 'b', marker_action: 'create' }],
    [
      3,
      'A touched',
      '2026-01-05T00:40:00Z',
      { timeframe: 'H1', marker_id: 'a', marker_action: 'update' },
    ],
    [4, 'B', '2026-01-05T00:45:00Z', { timeframe: 'M3', marker_id: 'b', marker_action: 'hide' }],
    [
      5,
      'ghost',
      '2026-01-05T00:50:00Z',
      { timeframe: 'M5', marker_id: 'x', marker_action: 'hide' },
    ],
    [6, 'plain', '2026-01-05T00:20:00Z', { timeframe: 'M5' }],
  ];
  const eventPayload = (sequence: number, text: string, time: string, details: object) => ({
    event_id: `0b1f3f0e-5c27-5d0e-8f55-6d1d2d6d7b0${String(sequence)}`,
    run_id: RUN,
    strategy_id: 'market-structure',
    sequence,
    event_time: time,
    type: 'MARKER',
    content: { text },
    details: { instrument: 'EURUSD', ...details },
  });

  it('after a reload: the update moves the text, the hidden marker is gone, timeframes are shown', async () => {
    const page = new ScreenFixture();
    page.harness.gateway.addRun({ run_id: RUN, state: 'running' });
    for (const [sequence, text, time, details] of ACTION_EVENTS) {
      page.harness.gateway.addEvent({
        run_id: RUN,
        sequence,
        type: 'MARKER',
        event_time: time,
        content: { text },
        details: { instrument: 'EURUSD', ...details },
      });
    }
    await page.open();
    await page.select(Timeframe.M5);
    await page.harness.settle();

    expect(page.text('marker-texts')).toBe('A touched,plain');
    expect(page.text('marker-timeframes')).toBe('H1,M5');
    expect(page.text('marker-labels')).toBe('●,●');
    expect(page.text('marker-candle-times')).toBe('2026-01-05T00:10:00Z,2026-01-05T00:20:00Z');
  });

  it('live: the same events give the same picture as the reload', async () => {
    const page = new ScreenFixture();
    page.harness.gateway.addRun({ run_id: RUN, state: 'running' });
    await page.open();
    await page.select(Timeframe.M5);
    await page.harness.settle();

    for (const [sequence, text, time, details] of ACTION_EVENTS) {
      await page.serverSends({
        type: 'strategy_event',
        payload: eventPayload(sequence, text, time, details),
      });
    }

    expect(page.text('marker-labels')).toBe('●,●');
    expect(page.text('marker-candle-times')).toBe('2026-01-05T00:10:00Z,2026-01-05T00:20:00Z');
  });
});

describe('Marker groups of one run (contract set 1.5.0)', () => {
  const PRESENTATION_EVENTS: [number, string, Record<string, unknown>][] = [
    [1, 'A', { marker_id: 'a', marker_action: 'create', marker_group: 'g', marker_symbol: 'A' }],
    [2, 'B', { marker_id: 'b', marker_action: 'create', marker_group: 'g', marker_symbol: 'B' }],
    [3, 'C', { marker_id: 'c', marker_action: 'create', marker_group: 'g', marker_text: 'C' }],
    [4, 'A2', { marker_id: 'a', marker_action: 'update', marker_color: '#111111' }],
    [5, 'B2', { marker_id: 'b', marker_action: 'update', marker_position: 'center' }],
    [6, 'C', { marker_id: 'c', marker_action: 'hide' }],
  ];
  const recordOf = (sequence: number, text: string, details: object) => ({
    run_id: RUN,
    sequence,
    type: 'MARKER',
    event_time: '2026-01-05T00:10:00Z',
    content: { text },
    details: { ...DETAILS, ...details },
  });
  const expectPicture = (page: ScreenFixture): void => {
    expect(page.text('marker-labels')).toBe('A,B');
    expect(page.text('marker-sides')).toBe('above,center');
    expect(page.text('marker-colours')).toBe('#111111,#94a3b8');
    expect(page.text('marker-tooltips')).toBe('A2 (H1) | B2 (H1)');
    expect(page.attribute('chart', 'data-marker-count')).toBe('2');
  };

  it('after a reload', async () => {
    const page = new ScreenFixture();
    page.harness.gateway.addRun({ run_id: RUN, state: 'running' });
    for (const [sequence, text, details] of PRESENTATION_EVENTS) {
      page.harness.gateway.addEvent(recordOf(sequence, text, details));
    }
    await page.open();
    await page.harness.settle();

    expectPicture(page);
  });

  it('live, with the groups redrawn at every step', async () => {
    const page = new ScreenFixture();
    page.harness.gateway.addRun({ run_id: RUN, state: 'running' });
    await page.open();
    await page.harness.settle();
    const send = async ([sequence, text, details]: (typeof PRESENTATION_EVENTS)[number]) =>
      page.serverSends({
        type: 'strategy_event',
        payload: {
          event_id: `0b1f3f0e-5c27-5d0e-8f55-6d1d2d6d7c0${String(sequence)}`,
          strategy_id: 'market-structure',
          ...recordOf(sequence, text, details),
        },
      });

    for (const event of PRESENTATION_EVENTS.slice(0, 3)) {
      await send(event);
    }

    expect(page.text('marker-labels')).toBe('A');
    expect(page.text('marker-tooltips')).toBe('A (H1)\nB (H1)\nC (H1)');

    for (const event of PRESENTATION_EVENTS.slice(3)) {
      await send(event);
    }

    expectPicture(page);
  });
});

describe('ConfigurationError', () => {
  it('says that the page cannot start and why', () => {
    render(<ConfigurationError reason="configuration is missing or invalid: instrument" />);

    expect(screen.getByTestId('config-error').textContent).toContain('cannot start');
    expect(screen.getByTestId('config-error').textContent).toContain('instrument');
    expect(screen.queryByTestId('chart')).toBeNull();
  });
});
