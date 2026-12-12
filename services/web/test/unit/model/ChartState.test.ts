import { describe, expect, it } from 'vitest';
import { Candle } from '../../../src/domain/Candle';
import { ChartState } from '../../../src/domain/ChartState';
import { DataFreshness } from '../../../src/domain/DataFreshness';
import { MarkerLayout } from '../../../src/domain/MarkerLayout';
import { MarkerVisibility } from '../../../src/domain/MarkerVisibility';
import { RunState } from '../../../src/domain/RunState';
import { SourceState } from '../../../src/domain/SourceState';
import { StrategyEvent } from '../../../src/domain/StrategyEvent';
import { Timeframe } from '../../../src/domain/Timeframe';
import { FakeClock } from '../../support/Doubles';
import { Fixtures } from '../../support/fixtures';

const RUN_A = '11111111-1111-4111-8111-111111111111';
const RUN_B = '22222222-2222-4222-8222-222222222222';

const setup = (timeframe = Timeframe.M5) => {
  const clock = new FakeClock();
  const state = new ChartState(
    'EURUSD',
    timeframe,
    new MarkerLayout(),
    new MarkerVisibility(),
    new DataFreshness(500, 0, clock),
  );
  const history = (name: string, count = 20) =>
    Fixtures.candles(name, '2026-01-05T00:00:00Z', count).map((record) => new Candle(record));
  return { state, clock, history };
};

const run = (overrides: Parameters<typeof Fixtures.run>[0] = {}): RunState =>
  new RunState(Fixtures.run({ run_id: RUN_A, ...overrides }));

const marker = (id: string, runId: string, eventTime: string): StrategyEvent =>
  new StrategyEvent(Fixtures.event({ event_id: id, run_id: runId, event_time: eventTime }));

const h1Marker = (id: string, eventTime: string): StrategyEvent =>
  new StrategyEvent(
    Fixtures.event({
      event_id: id,
      run_id: RUN_A,
      event_time: eventTime,
      details: { instrument: 'EURUSD', timeframe: 'H1' },
    }),
  );

describe('ChartState, which markers are drawn', () => {
  it('refreshes as often as its freshness asks', () => {
    const { state } = setup();

    expect(state.refreshIntervalMs()).toBe(250);
  });

  it('draws no marker while no run exists', () => {
    const { state, history } = setup();
    state.applyHistory(history('M5'));

    state.applyEvent(marker('a', RUN_A, '2026-01-05T00:10:00Z'));

    expect(state.view().snapshot.markerCount).toBe(0);
  });

  it('draws the markers of the latest run', () => {
    const { state, history } = setup();
    state.applyHistory(history('M5'));
    state.applyRun(run());

    state.applyEvents([
      marker('a', RUN_A, '2026-01-05T00:10:00Z'),
      marker('b', RUN_A, '2026-01-05T00:20:00Z'),
    ]);

    expect(state.view().snapshot.markerTimes()).toBe('2026-01-05T00:10:00Z,2026-01-05T00:20:00Z');
  });

  it('ignores the events of other runs', () => {
    const { state, history } = setup();
    state.applyHistory(history('M5'));
    state.applyRun(run());

    state.applyEvent(marker('other', RUN_B, '2026-01-05T00:10:00Z'));

    expect(state.view().snapshot.markerCount).toBe(0);
  });

  it('keeps the markers after the run stopped or failed', () => {
    const { state, history } = setup();
    state.applyHistory(history('M5'));
    state.applyRun(run({ state_version: 2 }));
    state.applyEvent(marker('a', RUN_A, '2026-01-05T00:10:00Z'));

    state.applyRun(run({ state: 'stopped', state_reason: 'user_request', state_version: 4 }));
    expect(state.view().snapshot.markerCount).toBe(1);

    state.applyRun(run({ state: 'failed', state_reason: 'process_exited', state_version: 5 }));
    expect(state.view().snapshot.markerCount).toBe(1);
  });

  it('replaces the markers when a new run becomes the latest one', () => {
    const { state, history } = setup();
    state.applyHistory(history('M5'));
    state.applyRun(run({ state: 'stopped', state_version: 4 }));
    state.applyEvent(marker('old', RUN_A, '2026-01-05T00:10:00Z'));

    const changed = state.applyRun(
      run({
        run_id: RUN_B,
        state: 'starting',
        state_version: 1,
        created_at: '2026-01-05T06:00:00Z',
      }),
    );
    state.applyEvent(marker('new', RUN_B, '2026-01-05T00:15:00Z'));

    expect(changed).toBe(true);
    expect(state.view().snapshot.markerTimes()).toBe('2026-01-05T00:15:00Z');
  });

  it('does not draw the markers of another instrument', () => {
    const { state, history } = setup();
    state.applyHistory(history('M5'));
    state.applyRun(run());

    state.applyEvent(
      new StrategyEvent(
        Fixtures.event({
          event_id: 'x',
          run_id: RUN_A,
          event_time: '2026-01-05T00:10:00Z',
          details: { instrument: 'GBPUSD', timeframe: 'M5' },
        }),
      ),
    );

    expect(state.view().snapshot.markerCount).toBe(0);
  });

  it('places the held events anew when the timeframe changes, without asking for them again', () => {
    const { state, history } = setup();
    state.applyHistory(history('M5', 20));
    state.applyRun(run());
    state.applyEvents([
      h1Marker('a', '2026-01-05T00:05:00Z'),
      h1Marker('b', '2026-01-05T00:10:00Z'),
    ]);

    state.selectTimeframe(Timeframe.M15);
    expect(state.view().snapshot.markerCount).toBe(0);
    state.applyHistory(history('M15', 5));

    const snapshot = state.view().snapshot;
    expect(snapshot.markerTimes()).toBe('2026-01-05T00:05:00Z,2026-01-05T00:10:00Z');
    expect(snapshot.markerCandleTimes()).toBe('2026-01-05T00:00:00Z,2026-01-05T00:00:00Z');
  });

  it('shows a marker once the candle it belongs to is loaded', () => {
    const { state } = setup();
    state.applyRun(run());
    state.applyEvent(marker('a', RUN_A, '2026-01-05T00:10:00Z'));
    expect(state.view().snapshot.markerCount).toBe(0);

    state.applyHistory(
      Fixtures.candles('M5', '2026-01-05T00:00:00Z', 5).map((record) => new Candle(record)),
    );

    expect(state.view().snapshot.markerCount).toBe(1);
  });
});

describe('ChartState, reset and sections', () => {
  it('drops candles, events and the run on a full reset and accepts lower sequences afterwards', () => {
    const { state, history } = setup();
    state.applyHistory(history('M5'));
    state.applyRun(run());
    state.applyEvent(marker('a', RUN_A, '2026-01-05T00:10:00Z'));

    state.resetAll();

    const view = state.view();
    expect(view.snapshot.candleCount).toBe(0);
    expect(view.run).toBeNull();
    state.applyRun(run());
    state.applyHistory(history('M5'));
    expect(state.view().snapshot.markerCount).toBe(0);
  });

  it('ignores a live candle of another timeframe', () => {
    const { state } = setup(Timeframe.M5);

    state.applyLiveCandle(new Candle(Fixtures.candle({ timeframe: 'M1' })));

    expect(state.view().snapshot.candleCount).toBe(0);
  });

  it('keeps a failed section in error until a request succeeds', () => {
    const { state } = setup();
    state.setSection('markers', 'error');

    state.startLoading('markers');
    expect(state.view().sections.markers).toBe('error');

    state.setSection('markers', 'ok');
    state.startLoading('markers');
    expect(state.view().sections.markers).toBe('loading');
  });

  it('allows Start without an active run and Stop with one, once the run section is loaded', () => {
    const { state } = setup();
    expect(state.view().canStart()).toBe(false);

    state.setSection('run', 'ok');
    expect(state.view().canStart()).toBe(true);
    expect(state.view().canStop()).toBe(false);

    state.applyRun(run({ state: 'running' }));
    expect(state.view().canStart()).toBe(false);
    expect(state.view().canStop()).toBe(true);

    state.applyRun(run({ state: 'stopped', state_version: 5 }));
    expect(state.view().canStart()).toBe(true);
    expect(state.view().canStop()).toBe(false);
  });

  it('is data unavailable exactly while the chart section is in error', () => {
    const { state } = setup();

    state.setSection('chart', 'error');
    expect(state.view().isDataUnavailable()).toBe(true);

    state.setSection('chart', 'ok');
    expect(state.view().isDataUnavailable()).toBe(false);
  });

  it('turns delayed when no candle message arrived for three update intervals', () => {
    const { state, clock, history } = setup();
    state.applyHistory(history('M5'));

    clock.advance(1600);
    expect(state.view().freshness.label).toBe('delayed');

    state.applyLiveCandle(
      new Candle(
        Fixtures.candle({ timeframe: 'M5', open_time: '2026-01-05T09:00:00Z', sequence: 9 }),
      ),
    );
    expect(state.view().freshness.label).toBe('fresh');
  });
});

describe('ChartState, rewind and source', () => {
  it('reports a rewound candle and applies nothing', () => {
    const { state, history } = setup(Timeframe.M1);
    state.applyHistory(history('M1', 5));

    const outcome = state.applyLiveCandle(
      new Candle(Fixtures.candle({ open_time: '2026-01-05T00:00:00Z', sequence: 99 })),
    );

    expect(outcome).toBe('rewound');
    expect(state.view().snapshot.candles[0]?.sequence).toBe(1);
  });

  it('reports applied and ignored candles', () => {
    const { state, history } = setup(Timeframe.M1);
    state.applyHistory(history('M1', 5));

    const next = state.applyLiveCandle(
      new Candle(Fixtures.candle({ open_time: '2026-01-05T00:05:00Z', sequence: 6 })),
    );
    const stale = state.applyLiveCandle(
      new Candle(Fixtures.candle({ open_time: '2026-01-05T00:05:00Z', sequence: 6 })),
    );

    expect([next, stale]).toEqual(['applied', 'ignored']);
  });

  it('takes the source label from the drawn candles until the source is read', () => {
    const { state, history } = setup(Timeframe.M1);

    expect(state.view().source).toBeNull();

    state.applyHistory(history('M1', 2));

    expect(state.view().source?.source).toBe('synthetic');
    expect(state.view().source?.instrument).toBe('EURUSD');
  });

  it('prefers the answer of the source endpoint and keeps it across a full load', () => {
    const { state } = setup(Timeframe.M1);

    state.applySource(
      SourceState.fromRecord({
        mode: 'replay',
        source: 'histdata',
        instrument: 'EURUSD',
        state: 'running',
        cursor_time: '2025-01-02T08:01:00Z',
      }),
    );
    state.resetAll();

    expect(state.view().source?.isReplay()).toBe(true);
    expect(state.view().source?.source).toBe('histdata');
  });
});

describe('ChartState, events of every timeframe and marker actions', () => {
  const timed = (id: string, sequence: number, timeframe: string, time: string): StrategyEvent =>
    new StrategyEvent(
      Fixtures.event({
        event_id: id,
        run_id: RUN_A,
        sequence,
        event_time: time,
        content: { text: id },
        details: { instrument: 'EURUSD', timeframe },
      }),
    );

  const action = (
    id: string,
    sequence: number,
    markerAction: string,
    markerId: string,
    time: string,
  ): StrategyEvent =>
    new StrategyEvent(
      Fixtures.event({
        event_id: id,
        run_id: RUN_A,
        sequence,
        event_time: time,
        content: { text: id },
        details: {
          instrument: 'EURUSD',
          timeframe: 'H1',
          marker_action: markerAction,
          marker_id: markerId,
        },
      }),
    );

  const timedAction = (
    id: string,
    sequence: number,
    markerAction: string,
    markerId: string,
    timeframe: string,
    time: string,
  ): StrategyEvent =>
    new StrategyEvent(
      Fixtures.event({
        event_id: id,
        run_id: RUN_A,
        sequence,
        event_time: time,
        content: { text: id },
        details: {
          instrument: 'EURUSD',
          timeframe,
          marker_action: markerAction,
          marker_id: markerId,
        },
      }),
    );

  it('draws on the M5 chart the M5 and H1 events, each named with its own timeframe', () => {
    const { state, history } = setup();
    state.applyHistory(history('M5'));
    state.applyRun(run());

    state.applyEvents([
      timed('m5', 1, 'M5', '2026-01-05T00:10:00Z'),
      timed('h1', 2, 'H1', '2026-01-05T00:10:00Z'),
      timed('m3', 3, 'M3', '2026-01-05T00:15:00Z'),
    ]);

    expect(state.view().snapshot.markerTooltips()).toBe('m5 (M5) | h1 (H1)');
  });

  it('a reload (all events at once) and the live flow (one by one) give the same picture', () => {
    const events = [
      action('create-a', 1, 'create', 'a', '2026-01-05T00:10:00Z'),
      action('create-b', 2, 'create', 'b', '2026-01-05T00:15:00Z'),
      action('update-a', 3, 'update', 'a', '2026-01-05T00:40:00Z'),
      action('hide-b', 4, 'hide', 'b', '2026-01-05T00:45:00Z'),
      timed('plain', 5, 'M5', '2026-01-05T00:20:00Z'),
    ];
    const reloaded = setup();
    reloaded.state.applyHistory(reloaded.history('M5'));
    reloaded.state.applyRun(run());
    reloaded.state.applyEvents(events);
    const live = setup();
    live.state.applyHistory(live.history('M5'));
    live.state.applyRun(run());
    for (const event of events) {
      live.state.applyEvent(event);
    }

    expect(reloaded.state.view().snapshot.markerTooltips()).toBe('update-a (H1) | plain (M5)');
    expect(live.state.view().snapshot.markerTooltips()).toBe(
      reloaded.state.view().snapshot.markerTooltips(),
    );
    expect(live.state.view().snapshot.markerCandleTimes()).toBe(
      reloaded.state.view().snapshot.markerCandleTimes(),
    );
  });

  it('an update and a hide without a create are kept in the log and draw nothing', () => {
    const { state, history } = setup();
    state.applyHistory(history('M5'));
    state.applyRun(run());

    state.applyEvents([
      action('update-x', 1, 'update', 'x', '2026-01-05T00:10:00Z'),
      action('hide-x', 2, 'hide', 'x', '2026-01-05T00:15:00Z'),
    ]);

    expect(state.view().snapshot.markerCount).toBe(0);
  });

  it('switching the chart timeframe keeps the markers in place', () => {
    const { state, history } = setup();
    state.applyHistory(history('M5'));
    state.applyRun(run());
    state.applyEvents([
      action('create-a', 1, 'create', 'a', '2026-01-05T00:35:00Z'),
      action('update-a', 2, 'update', 'a', '2026-01-05T01:00:00Z'),
    ]);

    state.selectTimeframe(Timeframe.M15);
    state.applyHistory(history('M15'));

    const snapshot = state.view().snapshot;
    expect([snapshot.markerTooltips(), snapshot.markerCandleTimes()]).toEqual([
      'update-a (H1)',
      '2026-01-05T00:30:00Z',
    ]);
  });

  it('switching M5 -> M3 -> H1 changes the placed markers by the chart timeframe', () => {
    const { state, history } = setup();
    state.applyHistory(history('M5'));
    state.applyRun(run());
    state.applyEvents([
      timed('m5', 1, 'M5', '2026-01-05T00:10:00Z'),
      timed('m3', 2, 'M3', '2026-01-05T00:15:00Z'),
      timed('h1', 3, 'H1', '2026-01-05T00:20:00Z'),
    ]);
    const tooltips: string[] = [state.view().snapshot.markerTooltips()];

    state.selectTimeframe(Timeframe.M3);
    state.applyHistory(history('M3'));
    tooltips.push(state.view().snapshot.markerTooltips());
    state.selectTimeframe(Timeframe.H1);
    state.applyHistory(history('H1', 5));
    tooltips.push(state.view().snapshot.markerTooltips());

    expect(tooltips).toEqual(['m5 (M5) | h1 (H1)', 'm3 (M3) | h1 (H1)', 'h1 (H1)']);
  });

  it('a hide of an M5 marker seen on M3 does not break the M5 picture after switching back', () => {
    const { state, history } = setup();
    state.applyHistory(history('M5'));
    state.applyRun(run());
    state.applyEvents([
      timedAction('create-a', 1, 'create', 'a', 'M5', '2026-01-05T00:10:00Z'),
      timedAction('create-b', 2, 'create', 'b', 'M5', '2026-01-05T00:15:00Z'),
    ]);

    state.selectTimeframe(Timeframe.M3);
    state.applyHistory(history('M3'));
    state.applyEvent(timedAction('hide-a', 3, 'hide', 'a', 'M5', '2026-01-05T00:20:00Z'));
    const onM3 = state.view().snapshot.markerCount;
    state.selectTimeframe(Timeframe.M5);
    state.applyHistory(history('M5'));

    expect([onM3, state.view().snapshot.markerTooltips()]).toEqual([0, 'create-b (M5)']);
  });
});
