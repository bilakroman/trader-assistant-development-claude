import { describe, expect, it } from 'vitest';
import { DataFreshness } from '../../../src/domain/DataFreshness';
import { InvalidModelError } from '../../../src/domain/errors';
import { SourceState } from '../../../src/domain/SourceState';
import { FakeClock } from '../../support/Doubles';

const INTERVAL_MS = 500;

const setup = () => {
  const clock = new FakeClock();
  return { clock, freshness: new DataFreshness(INTERVAL_MS, 0, clock) };
};

describe('DataFreshness', () => {
  it('asks for a reading every half update interval on a fast stream', () => {
    const { freshness } = setup();

    expect(freshness.refreshIntervalMs()).toBe(INTERVAL_MS / 2);
  });

  it('asks for a reading at least every second on a slow stream', () => {
    const freshness = new DataFreshness(5_000, 0, new FakeClock());

    expect(freshness.refreshIntervalMs()).toBe(1_000);
  });

  it('is fresh right after the stream started', () => {
    const { freshness } = setup();

    expect(freshness.reading().label).toBe('fresh');
    expect(freshness.reading().ageSeconds).toBe(0);
  });

  it('is fresh up to three update intervals without a message', () => {
    const { clock, freshness } = setup();

    clock.advance(3 * INTERVAL_MS);

    expect(freshness.reading().delayed).toBe(false);
  });

  it('is delayed after more than three update intervals', () => {
    const { clock, freshness } = setup();

    clock.advance(3 * INTERVAL_MS + 1);

    expect(freshness.reading().label).toBe('delayed');
  });

  it('is fresh again when a candle message arrives', () => {
    const { clock, freshness } = setup();
    clock.advance(10_000);

    freshness.recordUpdate();

    expect(freshness.reading().label).toBe('fresh');
  });

  it('reports the age of the last update in whole seconds', () => {
    const { clock, freshness } = setup();
    clock.advance(7_900);

    expect(freshness.reading().ageSeconds).toBe(7);
  });

  it('counts the age from now after a restart of the stream', () => {
    const { clock, freshness } = setup();
    clock.advance(10_000);

    freshness.restart();

    expect(freshness.reading().ageSeconds).toBe(0);
  });

  it('rejects an update interval that is not positive', () => {
    expect(() => new DataFreshness(0, 0, new FakeClock())).toThrow(InvalidModelError);
  });
});

const FLOOR_MS = 5000;
const replaySource = (state: 'running' | 'paused' | 'finished') =>
  SourceState.fromRecord({
    mode: 'replay',
    source: 'histdata',
    instrument: 'EURUSD',
    state,
    cursor_time: '2025-01-02T08:01:00Z',
  });

describe('DataFreshness, floor and end of replay (design-i3.md)', () => {
  const replay = () => {
    const clock = new FakeClock();
    return { clock, freshness: new DataFreshness(200, FLOOR_MS, clock) };
  };

  it('uses the floor when it is above three update intervals', () => {
    const { clock, freshness } = replay();

    clock.advance(FLOOR_MS);
    expect(freshness.reading().delayed).toBe(false);

    clock.advance(1);
    expect(freshness.reading().delayed).toBe(true);
  });

  it('uses three update intervals when they are above the floor', () => {
    const clock = new FakeClock();
    const freshness = new DataFreshness(4000, 1000, clock);

    clock.advance(12_000);
    expect(freshness.reading().delayed).toBe(false);

    clock.advance(1);
    expect(freshness.reading().delayed).toBe(true);
  });

  it('rejects a negative floor', () => {
    expect(() => new DataFreshness(200, -1, new FakeClock())).toThrow(InvalidModelError);
  });

  it('is never delayed once the replay has finished and keeps the age of that moment', () => {
    const { clock, freshness } = replay();
    clock.advance(3000);
    freshness.observeSource(replaySource('finished'));

    clock.advance(60_000);

    expect(freshness.reading().label).toBe('fresh');
    expect(freshness.reading().ageSeconds).toBe(3);
    expect(freshness.needsSourceCheck()).toBe(false);
  });

  it('stays fresh after finished when the stream restarts, for example on a timeframe change', () => {
    const { clock, freshness } = replay();
    freshness.observeSource(replaySource('finished'));

    freshness.restart();
    clock.advance(60_000);

    expect(freshness.reading().label).toBe('fresh');
  });

  it('is delayed again when the source says running after it said finished (replay restarted)', () => {
    const { clock, freshness } = replay();
    freshness.observeSource(replaySource('finished'));
    clock.advance(1);
    freshness.observeSource(replaySource('running'));

    clock.advance(FLOOR_MS + 1);
    freshness.observeSource(replaySource('running'));

    expect(freshness.reading().delayed).toBe(true);
  });

  it('is never delayed while the replay is paused and keeps the age of that moment', () => {
    const { clock, freshness } = replay();
    clock.advance(3000);
    freshness.observeSource(replaySource('paused'));

    clock.advance(60_000);
    freshness.observeSource(replaySource('paused'));

    expect(freshness.reading().label).toBe('fresh');
    expect(freshness.reading().ageSeconds).toBe(3);
    expect(freshness.needsSourceCheck()).toBe(false);
  });

  it('counts the age from the resume, not from the last candle before the pause', () => {
    const { clock, freshness } = replay();
    freshness.observeSource(replaySource('paused'));
    clock.advance(60_000);

    freshness.observeSource(replaySource('running'));

    expect(freshness.reading().delayed).toBe(false);
    expect(freshness.reading().ageSeconds).toBe(0);
  });

  it('is delayed again when no candle follows a resume and the source still says running', () => {
    const { clock, freshness } = replay();
    freshness.observeSource(replaySource('paused'));
    clock.advance(60_000);
    freshness.observeSource(replaySource('running'));

    clock.advance(FLOOR_MS + 1);
    const mustCheck = freshness.needsSourceCheck();
    freshness.observeSource(replaySource('running'));

    expect(mustCheck).toBe(true);
    expect(freshness.reading().delayed).toBe(true);
  });

  it('does not call a silent replay delayed before the source was read after the last candle', () => {
    const { clock, freshness } = replay();
    freshness.observeSource(replaySource('running'));
    clock.advance(1);
    freshness.recordUpdate();

    clock.advance(FLOOR_MS + 1);

    expect(freshness.reading().delayed).toBe(false);
    expect(freshness.needsSourceCheck()).toBe(true);
  });

  it('calls a silent replay delayed once the source confirmed that it still runs', () => {
    const { clock, freshness } = replay();
    freshness.recordUpdate();
    clock.advance(FLOOR_MS + 1);

    freshness.observeSource(replaySource('running'));

    expect(freshness.reading().delayed).toBe(true);
    expect(freshness.needsSourceCheck()).toBe(false);
  });

  it('needs no source check in generator mode, where silence is plain delay', () => {
    const { clock, freshness } = replay();
    freshness.observeSource(
      SourceState.fromRecord({
        mode: 'generator',
        source: 'synthetic',
        instrument: 'EURUSD',
        state: 'running',
      }),
    );
    clock.advance(FLOOR_MS + 1);

    expect(freshness.reading().delayed).toBe(true);
    expect(freshness.needsSourceCheck()).toBe(false);
  });
});
