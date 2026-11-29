// @vitest-environment jsdom
import { cleanup } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { Timeframe } from '../../src/domain/Timeframe';
import { Fixtures } from '../support/fixtures';
import { ScreenFixture } from '../support/ScreenFixture';

const RUN = '3f2a9c1e-7b4d-4e8a-9a55-1c2d3e4f5a6b';
const REPLAY = {
  mode: 'replay',
  source: 'histdata',
  instrument: 'EURUSD',
  state: 'running',
  cursor_time: '2025-01-02T08:01:00Z',
};
const FLOOR_REPLAY_MS = 60_000;

afterEach(cleanup);

/** Replay history: every candle of the source histdata, as the gateway serves it. */
const replayCandles = (screen: ScreenFixture): void => {
  for (const [name, minutes] of [
    ['M1', 1],
    ['M3', 3],
    ['M5', 5],
    ['M15', 15],
    ['H1', 60],
  ] as const) {
    const first = Date.parse('2026-01-05T00:00:00Z');
    screen.harness.gateway.candles.set(
      name,
      Array.from({ length: 300 }, (_, index) =>
        Fixtures.candle({
          timeframe: name,
          source: 'histdata',
          is_closed: true,
          sequence: index + 1,
          open_time: new Date(first + index * minutes * 60_000).toISOString().replace('.000Z', 'Z'),
        }),
      ),
    );
  }
};

describe('WorkspaceScreen, timeframe switcher with M3 and H1', () => {
  it('offers M1, M3, M5, M15 and H1 in this order and marks the default M1 as pressed', async () => {
    const screen = new ScreenFixture();
    await screen.open();

    expect(
      ['M1', 'M3', 'M5', 'M15', 'H1'].map((name) => screen.visible(`timeframe-${name}`)),
    ).toEqual([true, true, true, true, true]);
    expect(screen.attribute('timeframe-M1', 'aria-pressed')).toBe('true');
    expect(screen.attribute('timeframe-H1', 'aria-pressed')).toBe('false');
    expect(screen.attribute('chart', 'data-timeframe')).toBe('M1');
  });

  it('shows H1 candles after a click, with one candles request and no events request', async () => {
    const screen = new ScreenFixture();
    await screen.open();
    const before = screen.harness.gateway.requests.length;

    await screen.select(Timeframe.H1);

    expect(screen.attribute('timeframe-H1', 'aria-pressed')).toBe('true');
    expect(screen.attribute('chart', 'data-timeframe')).toBe('H1');
    expect(screen.attribute('chart', 'data-candle-count')).toBe('300');
    expect(screen.harness.gateway.requests.slice(before)).toEqual([
      'GET /api/v1/candles?instrument=EURUSD&timeframe=H1',
    ]);
  });

  it('shows M3 candles after a click, with one candles request and no events request', async () => {
    const screen = new ScreenFixture();
    await screen.open();
    const before = screen.harness.gateway.requests.length;

    await screen.select(Timeframe.M3);

    expect(screen.attribute('timeframe-M3', 'aria-pressed')).toBe('true');
    expect(screen.attribute('chart', 'data-timeframe')).toBe('M3');
    expect(screen.harness.gateway.requests.slice(before)).toEqual([
      'GET /api/v1/candles?instrument=EURUSD&timeframe=M3',
    ]);
  });

  it('remembers M3 for the next page load', async () => {
    const first = new ScreenFixture();
    await first.open();
    await first.select(Timeframe.M3);
    cleanup();

    const second = new ScreenFixture();
    second.store.write(
      'trader-assistant.timeframe',
      first.store.read('trader-assistant.timeframe') ?? '',
    );
    await second.open();

    expect(second.attribute('timeframe-M3', 'aria-pressed')).toBe('true');
    expect(second.attribute('chart', 'data-timeframe')).toBe('M3');
  });

  it('remembers H1 for the next page load', async () => {
    const first = new ScreenFixture();
    await first.open();
    await first.select(Timeframe.H1);
    cleanup();

    const second = new ScreenFixture();
    second.store.write(
      'trader-assistant.timeframe',
      first.store.read('trader-assistant.timeframe') ?? '',
    );
    await second.open();

    expect(second.attribute('timeframe-H1', 'aria-pressed')).toBe('true');
    expect(second.attribute('chart', 'data-timeframe')).toBe('H1');
  });
});

describe('WorkspaceScreen, source and replay state', () => {
  it('generator: source-label says Synthetic data and the instrument; synthetic-label is shown', async () => {
    const screen = new ScreenFixture();

    await screen.open();

    expect(screen.text('source-label')).toBe('Synthetic data EURUSD');
    expect(screen.attribute('source-label', 'data-source')).toBe('synthetic');
    expect(screen.attribute('source-label', 'data-instrument')).toBe('EURUSD');
    expect(screen.visible('synthetic-label')).toBe(true);
    expect(screen.visible('replay-cursor')).toBe(false);
    expect(screen.visible('replay-finished')).toBe(false);
  });

  it('replay: source-label says Historical data (histdata); no synthetic-label; the cursor in UTC', async () => {
    const screen = new ScreenFixture();
    screen.harness.gateway.source = REPLAY;
    replayCandles(screen);

    await screen.open();

    expect(screen.text('source-label')).toBe('Historical data (histdata) EURUSD');
    expect(screen.attribute('source-label', 'data-source')).toBe('histdata');
    expect(screen.attribute('source-label', 'data-instrument')).toBe('EURUSD');
    expect(screen.visible('synthetic-label')).toBe(false);
    expect(screen.text('replay-cursor')).toContain('2025-01-02 08:01 UTC');
    expect(screen.attribute('replay-cursor', 'data-time')).toBe('2025-01-02T08:01:00Z');
    expect(screen.visible('replay-finished')).toBe(false);
  });

  it('replay: the cursor follows the 10 s poll', async () => {
    const screen = new ScreenFixture();
    screen.harness.gateway.source = REPLAY;
    await screen.open();

    screen.harness.gateway.source = { ...REPLAY, cursor_time: '2025-01-02T09:45:00Z' };
    await screen.pollSource();

    expect(screen.attribute('replay-cursor', 'data-time')).toBe('2025-01-02T09:45:00Z');
    expect(screen.text('replay-cursor')).toContain('2025-01-02 09:45 UTC');
  });

  it('replay with another instrument: the label and the attribute carry it', async () => {
    const screen = new ScreenFixture();
    screen.harness.gateway.source = { ...REPLAY, instrument: 'GBPUSD' };

    await screen.open();

    expect(screen.attribute('source-label', 'data-instrument')).toBe('GBPUSD');
    expect(screen.text('source-label')).toBe('Historical data (histdata) GBPUSD');
  });

  it('replay finished from the start: replay-finished is shown, replay-cursor has no time', async () => {
    const screen = new ScreenFixture();
    screen.harness.gateway.source = { ...REPLAY, state: 'finished', cursor_time: undefined };

    await screen.open();

    expect(screen.visible('replay-finished')).toBe(true);
    expect(screen.attribute('replay-cursor', 'data-time')).toBe('');
  });

  it('replay finished: replay-finished appears with the poll and data-freshness stays fresh', async () => {
    const screen = new ScreenFixture();
    screen.harness.gateway.source = REPLAY;
    await screen.open();
    expect(screen.visible('replay-finished')).toBe(false);

    await screen.elapse(1);
    await screen.serverSends({
      type: 'candle',
      payload: Fixtures.candle({
        open_time: '2026-01-05T05:00:00Z',
        sequence: 301,
        source: 'histdata',
      }),
    });
    screen.harness.gateway.source = { ...REPLAY, state: 'finished' };
    await screen.pollSource();
    await screen.elapse(FLOOR_REPLAY_MS);

    expect(screen.visible('replay-finished')).toBe(true);
    expect(screen.text('data-freshness')).toBe('fresh');
    expect(screen.attribute('connection-status', 'class')).toContain('connected');
  });

  it('a silent replay is first checked against the source: finished stays fresh, running turns delayed', async () => {
    const finishing = new ScreenFixture();
    finishing.harness.gateway.source = REPLAY;
    await finishing.open();
    await finishing.elapse(1);
    await finishing.serverSends({
      type: 'candle',
      payload: Fixtures.candle({ open_time: '2026-01-05T05:00:00Z', sequence: 301 }),
    });
    finishing.harness.gateway.source = { ...REPLAY, state: 'finished' };

    await finishing.elapse(FLOOR_REPLAY_MS);

    expect(finishing.text('data-freshness')).toBe('fresh');
    expect(finishing.visible('replay-finished')).toBe(true);
    cleanup();

    const running = new ScreenFixture();
    running.harness.gateway.source = REPLAY;
    await running.open();
    await running.elapse(1);
    await running.serverSends({
      type: 'candle',
      payload: Fixtures.candle({ open_time: '2026-01-05T05:00:00Z', sequence: 301 }),
    });

    await running.elapse(FLOOR_REPLAY_MS);

    expect(running.text('data-freshness')).toBe('delayed');
    expect(running.visible('replay-finished')).toBe(false);
  });
});

describe('WorkspaceScreen, rewound stream', () => {
  it('loads everything again, empties the old run view and goes on with the new data', async () => {
    const screen = new ScreenFixture();
    screen.harness.gateway.source = REPLAY;
    const run = screen.harness.gateway.addRun({ run_id: RUN, state: 'running' });
    screen.harness.gateway.addEvent({
      run_id: run.run_id,
      event_time: '2026-01-05T00:05:00Z',
      type: 'BUY',
    });
    await screen.open();
    await screen.harness.settle();
    expect(screen.text('run-state')).toContain('running');
    expect(screen.attribute('chart', 'data-candle-count')).toBe('300');

    screen.harness.gateway.candles.set('M1', Fixtures.candles('M1', '2026-01-05T00:00:00Z', 4));
    screen.harness.gateway.runs.length = 0;
    screen.harness.gateway.events.length = 0;
    screen.harness.gateway.source = { ...REPLAY, cursor_time: '2025-01-01T22:03:00Z' };
    await screen.serverSends({
      type: 'candle',
      payload: Fixtures.candle({ open_time: '2026-01-05T00:00:00Z', sequence: 301 }),
    });

    expect(screen.attribute('chart', 'data-candle-count')).toBe('0');
    expect(screen.attribute('chart', 'data-marker-count')).toBe('0');

    await screen.confirmSubscriptions();

    expect(screen.attribute('chart', 'data-candle-count')).toBe('4');
    expect(screen.attribute('chart', 'data-marker-count')).toBe('0');
    expect(screen.attribute('replay-cursor', 'data-time')).toBe('2025-01-01T22:03:00Z');
    expect(screen.text('section-status-chart')).toBe('ok');
    expect(screen.visible('data-unavailable')).toBe(false);
  });
});
