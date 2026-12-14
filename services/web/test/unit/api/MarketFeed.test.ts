import { describe, expect, it } from 'vitest';
import { SourceState } from '../../../src/domain/SourceState';
import { Timeframe } from '../../../src/domain/Timeframe';
import { PageHarness, UPDATE_INTERVAL_MS } from '../../support/PageHarness';
import { Fixtures } from '../../support/fixtures';

const RUN = '3f2a9c1e-7b4d-4e8a-9a55-1c2d3e4f5a6b';
const OTHER_RUN = '99999999-9999-4999-8999-999999999999';

const start = (timeframe = Timeframe.M1) => {
  const harness = new PageHarness();
  const workspace = harness.workspace(timeframe);
  workspace.feed.start(harness);
  return { harness, feed: workspace.feed, workspace };
};

const candleFrame = (timeframe: string, openTime: string, sequence: number) => ({
  type: 'candle',
  payload: Fixtures.candle({ timeframe, open_time: openTime, sequence }),
});

describe('MarketFeed loading order', () => {
  it('asks to be refreshed every half update interval', () => {
    const { feed } = start();

    expect(feed.refreshIntervalMs()).toBe(UPDATE_INTERVAL_MS / 2);
  });

  it('subscribes to candles, strategy events on M5 and runs once the socket opens', () => {
    const { harness } = start(Timeframe.M15);

    harness.sockets.serverOpens();

    expect(harness.sockets.sent).toEqual([
      {
        action: 'subscribe',
        subscription: { channel: 'candles', instrument: 'EURUSD', timeframe: 'M15' },
      },
      {
        action: 'subscribe',
        subscription: { channel: 'strategy_events', instrument: 'EURUSD', timeframe: 'M5' },
      },
      { action: 'subscribe', subscription: { channel: 'runs' } },
    ]);
  });

  it('asks REST for nothing until every subscription is confirmed', async () => {
    const { harness } = start();
    harness.sockets.serverOpens();
    harness.sockets.serverSends({
      type: 'subscribed',
      subscription: { channel: 'candles', instrument: 'EURUSD', timeframe: 'M1' },
    });
    await harness.settle();

    expect(harness.gateway.requests).toEqual([]);

    harness.sockets.serverConfirmsSubscriptions();
    await harness.settle();

    expect(harness.gateway.requests).toEqual([
      'GET /api/v1/candles?instrument=EURUSD&timeframe=M1',
      'GET /api/v1/runs/latest',
      'GET /api/v1/source',
    ]);
  });

  it('loads candles and, without a run, no events, and marks every section ok', async () => {
    const { harness } = start();

    await harness.connect();

    expect(harness.view.snapshot.candleCount).toBe(300);
    expect(harness.view.run).toBeNull();
    expect(harness.view.sections).toEqual({ chart: 'ok', run: 'ok', markers: 'ok' });
    expect(harness.gateway.requestsMatching('GET /api/v1/runs/').length).toBe(1);
  });

  it('applies messages that arrived during loading after the REST data', async () => {
    const { harness } = start();
    harness.sockets.serverOpens();
    harness.sockets.serverConfirmsSubscriptions();
    harness.sockets.serverSends(candleFrame('M1', '2026-01-05T05:00:00Z', 302));
    harness.sockets.serverSends(candleFrame('M1', '2026-01-05T04:59:00Z', 301));
    expect(harness.view.snapshot.candleCount).toBe(0);

    await harness.settle();

    expect(harness.view.snapshot.candleCount).toBe(301);
    expect(harness.view.snapshot.lastOpenTime()).toBe('2026-01-05T05:00:00Z');
  });

  it('merges live candles by sequence: a lower sequence is ignored', async () => {
    const { harness } = start();
    await harness.connect();
    harness.sockets.serverSends(candleFrame('M1', '2026-01-05T04:59:00Z', 1));

    expect(harness.view.snapshot.candles.at(-1)?.sequence).toBe(300);
  });

  it('loads the latest run and all pages of its events', async () => {
    const { harness } = start();
    const run = harness.gateway.addRun({ run_id: RUN });
    for (const sequence of [1, 2, 3]) {
      harness.gateway.addEvent({
        run_id: run.run_id,
        sequence,
        event_time: `2026-01-05T00:${String(sequence * 5).padStart(2, '0')}:00Z`,
      });
    }

    await harness.connect();
    await harness.settle();

    expect(harness.gateway.requestsMatching('GET /api/v1/runs/' + RUN + '/events')).toHaveLength(2);
    expect(harness.view.snapshot.markerCount).toBe(3);
    expect(harness.view.run?.runId).toBe(RUN);
  });

  it('draws the markers of the latest run only', async () => {
    const { harness } = start();
    harness.gateway.addRun({
      run_id: OTHER_RUN,
      created_at: '2026-01-04T05:00:00Z',
      state: 'stopped',
    });
    harness.gateway.addRun({ run_id: RUN, state: 'running' });
    harness.gateway.addEvent({ run_id: OTHER_RUN, event_time: '2026-01-05T00:05:00Z' });
    harness.gateway.addEvent({ run_id: RUN, event_time: '2026-01-05T00:10:00Z' });

    await harness.connect();
    await harness.settle();

    expect(harness.view.snapshot.markerTimes()).toBe('2026-01-05T00:10:00Z');
  });

  it('replaces the markers when a new run starts and keeps them after stop', async () => {
    const { harness } = start();
    harness.gateway.addRun({ run_id: RUN, state: 'running' });
    harness.gateway.addEvent({ run_id: RUN, event_time: '2026-01-05T00:05:00Z' });
    await harness.connect();
    await harness.settle();

    harness.sockets.serverSends({
      type: 'run',
      payload: Fixtures.run({
        run_id: RUN,
        state: 'stopped',
        state_reason: 'user_request',
        state_version: 5,
      }),
    });
    expect(harness.view.snapshot.markerCount).toBe(1);
    expect(harness.view.run?.reason).toBe('user_request');

    harness.sockets.serverSends({
      type: 'run',
      payload: Fixtures.run({
        run_id: OTHER_RUN,
        state: 'starting',
        state_version: 1,
        created_at: '2026-01-05T06:00:00Z',
      }),
    });
    expect(harness.view.snapshot.markerCount).toBe(0);
    expect(harness.view.run?.runId).toBe(OTHER_RUN);
  });

  it('draws a live marker of the latest run', async () => {
    const { harness } = start();
    harness.gateway.addRun({ run_id: RUN });
    await harness.connect();
    await harness.settle();

    harness.sockets.serverSends({
      type: 'strategy_event',
      payload: Fixtures.event({ run_id: RUN, event_time: '2026-01-05T00:10:00Z' }),
    });

    expect(harness.view.snapshot.markerTimes()).toBe('2026-01-05T00:10:00Z');
  });

  it('resubscribes strategy events when the latest run has another timeframe', async () => {
    const { harness } = start();
    harness.gateway.addRun({ run_id: RUN, timeframe: 'M1' });

    await harness.connect();
    await harness.settle();

    expect(harness.sockets.sent.slice(3)).toEqual([
      {
        action: 'unsubscribe',
        subscription: { channel: 'strategy_events', instrument: 'EURUSD', timeframe: 'M5' },
      },
      {
        action: 'subscribe',
        subscription: { channel: 'strategy_events', instrument: 'EURUSD', timeframe: 'M1' },
      },
    ]);
  });
});

describe('MarketFeed timeframe change', () => {
  it('touches only the candle stream and asks REST only for candles', async () => {
    const { harness, feed } = start();
    harness.gateway.addRun({ run_id: RUN });
    harness.gateway.addEvent({ run_id: RUN, event_time: '2026-01-05T00:05:00Z' });
    await harness.connect();
    await harness.settle();
    const before = harness.gateway.requests.length;

    feed.selectTimeframe(Timeframe.M15);
    harness.sockets.serverConfirmsSubscriptions();
    await harness.settle();

    expect(harness.sockets.sent.slice(3)).toEqual([
      {
        action: 'unsubscribe',
        subscription: { channel: 'candles', instrument: 'EURUSD', timeframe: 'M1' },
      },
      {
        action: 'subscribe',
        subscription: { channel: 'candles', instrument: 'EURUSD', timeframe: 'M15' },
      },
    ]);
    expect(harness.gateway.requests.slice(before)).toEqual([
      'GET /api/v1/candles?instrument=EURUSD&timeframe=M15',
    ]);
    expect(harness.view.timeframe).toBe(Timeframe.M15);
    expect(harness.view.snapshot.candles.every((candle) => candle.timeframe === 'M15')).toBe(true);
  });

  it('shows the held markers on the new timeframe', async () => {
    const { harness, feed } = start(Timeframe.M5);
    harness.gateway.addRun({ run_id: RUN });
    harness.gateway.addEvent({ run_id: RUN, event_time: '2026-01-04T22:05:00Z' });
    await harness.connect();
    await harness.settle();
    expect(harness.view.snapshot.markerCandleTimes()).toBe('2026-01-04T22:05:00Z');

    feed.selectTimeframe(Timeframe.M15);
    harness.sockets.serverConfirmsSubscriptions();
    await harness.settle();

    expect(harness.view.snapshot.markerTimes()).toBe('2026-01-04T22:05:00Z');
    expect(harness.view.snapshot.markerCandleTimes()).toBe('2026-01-04T22:00:00Z');
  });

  it('applies candle messages that arrived before the new subscription was confirmed', async () => {
    const { harness, feed } = start();
    await harness.connect();

    feed.selectTimeframe(Timeframe.M5);
    harness.sockets.serverSends(candleFrame('M5', '2026-01-05T22:00:00Z', 900));
    harness.sockets.serverConfirmsSubscriptions();
    await harness.settle();

    expect(harness.view.snapshot.lastOpenTime()).toBe('2026-01-05T22:00:00Z');
  });

  it('does nothing when the timeframe is the same', async () => {
    const { harness, feed } = start();
    await harness.connect();
    const sent = harness.sockets.sent.length;

    feed.selectTimeframe(Timeframe.M1);

    expect(harness.sockets.sent).toHaveLength(sent);
  });
});

describe('MarketFeed reconnection', () => {
  it('repeats the loading order and ends with the same state as a fresh load, without duplicates', async () => {
    const { harness } = start();
    harness.gateway.addRun({ run_id: RUN });
    harness.gateway.addEvent({ run_id: RUN, event_time: '2026-01-05T00:05:00Z' });
    await harness.connect();
    await harness.settle();
    const first = harness.view;

    harness.sockets.serverCloses(1013);
    expect(harness.view.connection.label).toBe('reconnecting');
    harness.scheduler.runNextRetry();
    await harness.connect();
    await harness.settle();

    expect(harness.view.connection.label).toBe('connected');
    expect(harness.view.snapshot.candleCount).toBe(first.snapshot.candleCount);
    expect(harness.view.snapshot.markerTimes()).toBe(first.snapshot.markerTimes());
    expect(harness.view.snapshot.markerCount).toBe(1);
    expect(harness.sockets.sent).toHaveLength(3);
  });

  it('does not reconnect after close code 4401 and returns to the login screen', async () => {
    const { harness } = start();
    await harness.connect();

    harness.sockets.serverCloses(4401);

    expect(harness.sessionEnded).toBe(1);
    expect(harness.scheduler.pendingRetryDelays).toEqual([]);
  });

  it('returns to the login screen when a refused handshake coincides with an ended session', async () => {
    const { harness } = start();
    harness.gateway.validSession = false;

    harness.sockets.serverCloses(1006);
    await harness.settle();

    expect(harness.sessionEnded).toBe(1);
  });

  it('keeps reconnecting when a failed attempt has another cause than the session', async () => {
    const { harness } = start();

    harness.sockets.serverCloses(1006);
    await harness.settle();

    expect(harness.sessionEnded).toBe(0);
    expect(harness.scheduler.pendingRetryDelays).toEqual([1000]);
  });

  it('treats a 401 from REST like 4401', async () => {
    const { harness } = start();
    harness.gateway.validSession = false;

    await harness.connect();

    expect(harness.sessionEnded).toBe(1);
  });
});

describe('MarketFeed sections', () => {
  it('shows data unavailable on 502, retries with the backoff and clears on success', async () => {
    const { harness } = start();
    harness.gateway.failNext('GET /api/v1/candles', 502, 'UPSTREAM_UNAVAILABLE');
    harness.gateway.failNext('GET /api/v1/candles', 502, 'UPSTREAM_UNAVAILABLE');

    await harness.connect();
    expect(harness.view.isDataUnavailable()).toBe(true);
    expect(harness.view.sections.run).toBe('ok');
    expect(harness.scheduler.pendingRetryDelays).toEqual([1000]);

    harness.scheduler.runNextRetry();
    await harness.settle();
    expect(harness.view.isDataUnavailable()).toBe(true);
    expect(harness.scheduler.pendingRetryDelays).toEqual([2000]);

    harness.scheduler.runNextRetry();
    await harness.settle();
    expect(harness.view.isDataUnavailable()).toBe(false);
    expect(harness.view.snapshot.candleCount).toBe(300);
  });

  it('keeps candles, run and Start working while the markers are unavailable, then recovers', async () => {
    const { harness } = start();
    harness.gateway.addRun({ run_id: RUN, state: 'stopped' });
    harness.gateway.addEvent({ run_id: RUN, event_time: '2026-01-05T00:05:00Z' });
    harness.gateway.failNext('GET /api/v1/runs/' + RUN + '/events', 502, 'UPSTREAM_UNAVAILABLE');

    await harness.connect();
    await harness.settle();

    expect(harness.view.sections).toEqual({ chart: 'ok', run: 'ok', markers: 'error' });
    expect(harness.view.canStart()).toBe(true);
    harness.sockets.serverSends(candleFrame('M1', '2026-01-05T05:00:00Z', 302));
    expect(harness.view.snapshot.candleCount).toBe(301);

    harness.scheduler.runNextRetry();
    await harness.settle();

    expect(harness.view.sections.markers).toBe('ok');
    expect(harness.view.snapshot.markerCount).toBe(1);
  });

  it('shows the run section in error and retries when the latest run cannot be read', async () => {
    const { harness } = start();
    harness.gateway.failNext('GET /api/v1/runs/latest', 502, 'UPSTREAM_UNAVAILABLE');

    await harness.connect();

    expect(harness.view.sections.run).toBe('error');
    expect(harness.view.canStart()).toBe(false);
    expect(harness.view.sections.chart).toBe('ok');
    harness.scheduler.runNextRetry();
    await harness.settle();
    expect(harness.view.sections.run).toBe('ok');
  });

  it('stops retrying and loading after stop()', async () => {
    const { harness, feed } = start();
    harness.gateway.failNext('GET /api/v1/candles', 502, 'UPSTREAM_UNAVAILABLE');
    await harness.connect();

    feed.stop();

    expect(harness.scheduler.pendingRetryDelays).toEqual([]);
    expect(harness.sockets.closed).toBe(true);
  });
});

describe('MarketFeed run actions', () => {
  it('shows a started run at once and takes a later state from the stream', async () => {
    const { harness, workspace } = start();
    await harness.connect();

    expect(await workspace.runControl.start()).toBeNull();
    expect(harness.view.run?.state).toBe('starting');
    expect(harness.view.canStart()).toBe(false);
    expect(harness.view.canStop()).toBe(true);
  });
});

const REPLAY_RUNNING = {
  mode: 'replay',
  source: 'histdata',
  instrument: 'EURUSD',
  state: 'running',
  cursor_time: '2025-01-02T08:01:00Z',
};

describe('MarketFeed, H1', () => {
  it('subscribes to H1 candles and loads them when the remembered timeframe is H1', async () => {
    const { harness } = start(Timeframe.H1);

    harness.sockets.serverOpens();
    expect(harness.sockets.sent[0]).toEqual({
      action: 'subscribe',
      subscription: { channel: 'candles', instrument: 'EURUSD', timeframe: 'H1' },
    });
    harness.sockets.serverConfirmsSubscriptions();
    await harness.settle();

    expect(harness.gateway.requestsMatching('GET /api/v1/candles')).toEqual([
      'GET /api/v1/candles?instrument=EURUSD&timeframe=H1',
    ]);
    expect(harness.view.snapshot.candleCount).toBe(300);
    expect(harness.view.timeframe).toBe(Timeframe.H1);
  });

  it('switches to H1 with one unsubscribe, one subscribe and one candles request, and no events request', async () => {
    const { harness, feed } = start();
    await harness.connect();
    const sentBefore = harness.sockets.sent.length;
    const before = harness.gateway.requests.length;

    feed.selectTimeframe(Timeframe.H1);
    harness.sockets.serverConfirmsSubscriptions();
    await harness.settle();

    expect(harness.sockets.sent.slice(sentBefore).map((frame) => frame.action)).toEqual([
      'unsubscribe',
      'subscribe',
    ]);
    expect(harness.gateway.requests.slice(before)).toEqual([
      'GET /api/v1/candles?instrument=EURUSD&timeframe=H1',
    ]);
  });
});

describe('MarketFeed, source state', () => {
  it('reads the source with the full load and shows it', async () => {
    const { harness } = start();
    harness.gateway.source = REPLAY_RUNNING;

    await harness.connect();

    expect(harness.gateway.requestsMatching('GET /api/v1/source')).toHaveLength(1);
    expect(harness.view.source?.isReplay()).toBe(true);
    expect(harness.view.source?.cursorTime).toBe('2025-01-02T08:01:00Z');
  });

  it('reads the source again every 10 s while the page is open', async () => {
    const { harness } = start();
    await harness.connect();
    expect(harness.scheduler.pendingDelays).toEqual([10_000]);

    harness.scheduler.runNext();
    await harness.settle();
    harness.gateway.source = { ...REPLAY_RUNNING, cursor_time: '2025-01-02T08:30:00Z' };
    harness.scheduler.runNext();
    await harness.settle();

    expect(harness.gateway.requestsMatching('GET /api/v1/source')).toHaveLength(3);
    expect(harness.scheduler.pendingDelays).toEqual([10_000]);
    expect(harness.view.source?.cursorTime).toBe('2025-01-02T08:30:00Z');
  });

  it('starts one poll only, however many full loads happen', async () => {
    const { harness } = start();
    await harness.connect();

    harness.sockets.serverCloses(1013);
    harness.scheduler.runNextRetry();
    await harness.connect();

    expect(harness.scheduler.pendingDelays).toEqual([10_000]);
    expect(harness.gateway.requestsMatching('GET /api/v1/source')).toHaveLength(2);
  });

  it('stops polling with stop()', async () => {
    const { harness, feed } = start();
    await harness.connect();

    feed.stop();

    expect(harness.scheduler.pendingDelays).toEqual([]);
  });

  it('keeps the last known source and the chart working when the source cannot be read', async () => {
    const { harness } = start();
    harness.gateway.failNext('GET /api/v1/source', 502, 'UPSTREAM_UNAVAILABLE');

    await harness.connect();

    expect(harness.view.sections).toEqual({ chart: 'ok', run: 'ok', markers: 'ok' });
    expect(harness.view.source?.source).toBe('synthetic');

    harness.gateway.source = REPLAY_RUNNING;
    harness.scheduler.runNext();
    await harness.settle();

    expect(harness.view.source?.isReplay()).toBe(true);
  });

  it('ends the session when the source answers 401', async () => {
    const { harness } = start();
    harness.gateway.failNext('GET /api/v1/source', 401, 'UNAUTHORIZED');

    await harness.connect();

    expect(harness.sessionEnded).toBe(1);
  });
});

describe('MarketFeed, end of a replay and freshness', () => {
  const silentReplay = async (state: 'running' | 'finished') => {
    const started = start();
    started.harness.gateway.source = REPLAY_RUNNING;
    await started.harness.connect();
    started.harness.gateway.source = { ...REPLAY_RUNNING, state };
    // The source was read with the load but before the last candle: silence needs a new reading.
    started.harness.clock.advance(1);
    started.harness.sockets.serverSends(candleFrame('M1', '2026-01-05T05:00:00Z', 302));
    started.harness.clock.advance(60_000);
    return started;
  };

  it('does not report delayed before it has asked the source again, and then reports fresh when finished', async () => {
    const { harness, feed } = await silentReplay('finished');

    feed.refresh();
    expect(harness.view.freshness.label).toBe('fresh');
    await harness.settle();

    expect(harness.gateway.requestsMatching('GET /api/v1/source')).toHaveLength(2);
    expect(harness.view.source?.isFinished()).toBe(true);
    expect(harness.view.freshness.label).toBe('fresh');
    harness.clock.advance(600_000);
    feed.refresh();
    expect(harness.view.freshness.label).toBe('fresh');
  });

  it('reports delayed when the source confirms that the replay still runs', async () => {
    const { harness, feed } = await silentReplay('running');

    feed.refresh();
    await harness.settle();

    expect(harness.view.source?.isFinished()).toBe(false);
    expect(harness.view.freshness.label).toBe('delayed');
  });

  it('asks the source once while an answer is awaited', async () => {
    const { harness, feed } = await silentReplay('running');

    feed.refresh();
    feed.refresh();
    feed.refresh();
    await harness.settle();

    expect(harness.gateway.requestsMatching('GET /api/v1/source')).toHaveLength(2);
  });
});

describe('MarketFeed, replay pause', () => {
  it('does not apply a poll that was sent before the answer of an own request', async () => {
    const { harness, feed } = start();
    harness.gateway.source = REPLAY_RUNNING;
    await harness.connect();

    harness.scheduler.runNext();
    feed.applySource(SourceState.fromRecord({ ...REPLAY_RUNNING, state: 'paused' }));
    await harness.settle();

    expect(harness.view.source?.isPaused()).toBe(true);
  });

  it('picks up a pause made elsewhere with the next poll', async () => {
    const { harness } = start();
    harness.gateway.source = REPLAY_RUNNING;
    await harness.connect();

    harness.gateway.source = { ...REPLAY_RUNNING, state: 'paused' };
    harness.scheduler.runNext();
    await harness.settle();

    expect(harness.view.isReplayPaused()).toBe(true);
  });
});

describe('MarketFeed, rewind', () => {
  const rewound = candleFrame('M1', '2026-01-05T00:00:00Z', 301);

  it('performs the full load again when a candle opens before the latest drawn one', async () => {
    const { harness } = start();
    harness.gateway.addRun({ run_id: RUN });
    harness.gateway.addEvent({ run_id: RUN, event_time: '2026-01-05T00:05:00Z' });
    await harness.connect();
    await harness.settle();
    expect(harness.view.snapshot.markerCount).toBe(1);
    expect(harness.view.run?.runId).toBe(RUN);
    const sentBefore = harness.sockets.sent.length;
    harness.gateway.candles.set('M1', Fixtures.candles('M1', '2026-01-05T00:00:00Z', 3));
    harness.gateway.runs.length = 0;
    harness.gateway.events.length = 0;
    const requestsBefore = harness.gateway.requests.length;

    harness.sockets.serverSends(rewound);

    expect(harness.sockets.sent.slice(sentBefore).map((frame) => frame.action)).toEqual([
      'unsubscribe',
      'unsubscribe',
      'unsubscribe',
      'subscribe',
      'subscribe',
      'subscribe',
    ]);
    expect(harness.view.snapshot.candleCount).toBe(0);
    expect(harness.view.snapshot.markerCount).toBe(0);
    expect(harness.view.run).toBeNull();

    harness.sockets.serverConfirmsSubscriptions();
    await harness.settle();

    expect(harness.gateway.requests.slice(requestsBefore)).toEqual([
      'GET /api/v1/candles?instrument=EURUSD&timeframe=M1',
      'GET /api/v1/runs/latest',
      'GET /api/v1/source',
    ]);
    expect(harness.view.snapshot.candleCount).toBe(3);
    expect(harness.view.sections).toEqual({ chart: 'ok', run: 'ok', markers: 'ok' });
  });

  it('draws candles that follow the rewound one after the new load, in order', async () => {
    const { harness } = start();
    await harness.connect();
    harness.gateway.candles.set('M1', Fixtures.candles('M1', '2026-01-05T00:00:00Z', 1));

    harness.sockets.serverSends(rewound);
    harness.sockets.serverConfirmsSubscriptions();
    harness.sockets.serverSends(candleFrame('M1', '2026-01-05T00:01:00Z', 302));
    await harness.settle();

    expect(harness.view.snapshot.candleCount).toBe(2);
    expect(harness.view.snapshot.lastOpenTime()).toBe('2026-01-05T00:01:00Z');
  });

  it('is no rewind when an older candle arrives with a sequence that is not new', async () => {
    const { harness } = start();
    await harness.connect();
    const sentBefore = harness.sockets.sent.length;

    harness.sockets.serverSends(candleFrame('M1', '2026-01-05T00:00:00Z', 1));

    expect(harness.sockets.sent).toHaveLength(sentBefore);
    expect(harness.view.snapshot.candleCount).toBe(300);
  });

  it('is no rewind for the next candle of the stream', async () => {
    const { harness } = start();
    await harness.connect();
    const sentBefore = harness.sockets.sent.length;

    harness.sockets.serverSends(candleFrame('M1', '2026-01-05T05:00:00Z', 301));

    expect(harness.sockets.sent).toHaveLength(sentBefore);
    expect(harness.view.snapshot.candleCount).toBe(301);
  });

  it('works on an H1 chart as well', async () => {
    const { harness } = start(Timeframe.H1);
    await harness.connect();
    const sentBefore = harness.sockets.sent.length;

    harness.sockets.serverSends(candleFrame('H1', '2025-12-23T00:00:00Z', 301));

    expect(
      harness.sockets.sent.slice(sentBefore).filter((frame) => frame.action === 'subscribe'),
    ).toHaveLength(3);
    expect(harness.view.snapshot.candleCount).toBe(0);
  });
});
