import { describe, expect, it } from 'vitest';
import { InvalidModelError } from '../../../src/domain/errors';
import { RunState } from '../../../src/domain/RunState';
import { RunTracker } from '../../../src/domain/RunTracker';
import { Fixtures } from '../../support/fixtures';

const RUN_A = '11111111-1111-4111-8111-111111111111';
const RUN_B = '22222222-2222-4222-8222-222222222222';

const run = (overrides: Parameters<typeof Fixtures.run>[0] = {}): RunState =>
  new RunState(Fixtures.run({ run_id: RUN_A, ...overrides }));

describe('RunState', () => {
  it('is active in starting, running and stopping only', () => {
    const states = ['created', 'starting', 'running', 'waiting_for_data', 'stopping', 'stopped'];

    expect(states.filter((state) => run({ state }).isActive())).toEqual([
      'starting',
      'running',
      'stopping',
    ]);
  });

  it('keeps the reason of a stopped run', () => {
    expect(run({ state: 'stopped', state_reason: 'user_request' }).reason).toBe('user_request');
    expect(run().reason).toBeNull();
  });

  it('rejects a state or a state_version the contract does not allow', () => {
    expect(() => run({ state: 'exploded' })).toThrow(InvalidModelError);
    expect(() => run({ state_version: 0 })).toThrow(InvalidModelError);
    expect(() => run({ created_at: 'yesterday' })).toThrow(InvalidModelError);
  });

  it('supersedes the same run only with a higher state_version', () => {
    expect(run({ state_version: 3 }).supersedes(run({ state_version: 2 }))).toBe(true);
    expect(run({ state_version: 2 }).supersedes(run({ state_version: 2 }))).toBe(false);
    expect(run({ state_version: 1 }).supersedes(run({ state_version: 2 }))).toBe(false);
    expect(run({ run_id: RUN_B, state_version: 9 }).supersedes(run())).toBe(false);
  });
});

describe('RunTracker', () => {
  it('has no run at first', () => {
    expect(new RunTracker().current()).toBeNull();
  });

  it('keeps the representation with the highest state_version', () => {
    const tracker = new RunTracker();
    tracker.apply(run({ state: 'running', state_version: 2 }));

    expect(tracker.apply(run({ state: 'starting', state_version: 1 }))).toBe(false);
    expect(tracker.apply(run({ state: 'stopping', state_version: 3 }))).toBe(true);
    expect(tracker.current()?.state).toBe('stopping');
  });

  it('makes a run created later the latest run', () => {
    const tracker = new RunTracker();
    tracker.apply(run({ state: 'stopped', state_version: 4 }));

    const changed = tracker.apply(
      run({
        run_id: RUN_B,
        state: 'starting',
        state_version: 1,
        created_at: '2026-01-05T06:00:00Z',
      }),
    );

    expect(changed).toBe(true);
    expect(tracker.current()?.runId).toBe(RUN_B);
  });

  it('ignores a message about a run older than the latest one', () => {
    const tracker = new RunTracker();
    tracker.apply(run({ run_id: RUN_B, created_at: '2026-01-05T06:00:00Z' }));

    expect(tracker.apply(run({ state: 'starting', state_version: 9 }))).toBe(false);
    expect(tracker.current()?.runId).toBe(RUN_B);
  });

  it('forgets the run on reset', () => {
    const tracker = new RunTracker();
    tracker.apply(run());

    tracker.reset();

    expect(tracker.current()).toBeNull();
  });
});
