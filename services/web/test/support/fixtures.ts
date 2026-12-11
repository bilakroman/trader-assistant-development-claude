import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { CandleRecord } from '../../src/domain/Candle';
import { RunRecord } from '../../src/domain/RunState';
import { StrategyEventRecord } from '../../src/domain/StrategyEvent';

export interface LiveFrame {
  readonly type: string;
  readonly payload: unknown;
}

const read = (name: string): unknown =>
  JSON.parse(readFileSync(join(import.meta.dirname, '..', 'fixtures', name), 'utf8')) as unknown;

/** Fixture access: the history the mock gateway serves and the frames it pushes. */
class FixtureSet {
  history(): { readonly items: readonly CandleRecord[] } {
    return read('history.json') as { items: CandleRecord[] };
  }

  liveFrames(): readonly LiveFrame[] {
    return read('live-frames.json') as LiveFrame[];
  }

  candle(overrides: Partial<CandleRecord> = {}): CandleRecord {
    return {
      instrument: 'EURUSD',
      timeframe: 'M1',
      open_time: '2026-01-05T00:00:00Z',
      open: '1.08500',
      high: '1.08600',
      low: '1.08400',
      close: '1.08550',
      is_closed: false,
      source: 'synthetic',
      sequence: 1,
      ...overrides,
    };
  }

  /** `count` consecutive candles of the timeframe starting at `start`, all closed, sequences 1..count. */
  candles(timeframe: string, start: string, count: number): CandleRecord[] {
    const minutes = { M1: 1, M3: 3, M5: 5, M15: 15, H1: 60 }[timeframe] ?? 1;
    const first = Date.parse(start);
    return Array.from({ length: count }, (_, index) =>
      this.candle({
        timeframe,
        open_time: new Date(first + index * minutes * 60_000).toISOString().replace('.000Z', 'Z'),
        sequence: index + 1,
        is_closed: true,
      }),
    );
  }

  run(overrides: Partial<RunRecord> = {}): RunRecord {
    return {
      run_id: '3f2a9c1e-7b4d-4e8a-9a55-1c2d3e4f5a6b',
      strategy_id: 'every-fifth-candle',
      instrument: 'EURUSD',
      timeframe: 'M5',
      mode: 'live',
      state: 'running',
      state_version: 2,
      created_at: '2026-01-05T05:00:00Z',
      updated_at: '2026-01-05T05:00:05Z',
      ...overrides,
    };
  }

  event(overrides: Partial<StrategyEventRecord> = {}): StrategyEventRecord {
    return {
      event_id: '0b1f3f0e-5c27-5d0e-8f55-6d1d2d6d7a01',
      run_id: '3f2a9c1e-7b4d-4e8a-9a55-1c2d3e4f5a6b',
      strategy_id: 'every-fifth-candle',
      sequence: 1,
      event_time: '2026-01-05T00:00:00Z',
      type: 'MARKER',
      content: { text: 'marker' },
      details: { instrument: 'EURUSD', timeframe: 'H1' },
      ...overrides,
    };
  }
}

export const Fixtures = new FixtureSet();
