import { describe, expect, it } from 'vitest';
import { EventLog } from '../../../src/domain/EventLog';
import { StrategyEvent } from '../../../src/domain/StrategyEvent';
import { Fixtures } from '../../support/fixtures';

const RUN_A = '11111111-1111-4111-8111-111111111111';
const RUN_B = '22222222-2222-4222-8222-222222222222';

const eventOf = (
  id: string,
  overrides: Parameters<typeof Fixtures.event>[0] = {},
): StrategyEvent => new StrategyEvent(Fixtures.event({ event_id: id, run_id: RUN_A, ...overrides }));

describe('EventLog', () => {
  it('deduplicates events by event_id', () => {
    const log = new EventLog();

    expect(log.add(eventOf('a'))).toBe(true);
    expect(log.add(eventOf('a'))).toBe(false);
    expect(log.size).toBe(1);
  });

  it('keeps events of types that are not drawn', () => {
    const log = new EventLog();
    log.add(eventOf('a', { type: 'MESSAGE' }));

    expect(log.all()).toHaveLength(1);
  });

  it('forgets everything on reset, so the same events can be added again', () => {
    const log = new EventLog();
    log.add(eventOf('a'));

    log.reset();

    expect(log.size).toBe(0);
    expect(log.add(eventOf('a'))).toBe(true);
  });

  it('retains only the events of the given run', () => {
    const log = new EventLog();
    log.add(eventOf('a', { run_id: RUN_A }));
    log.add(eventOf('b', { run_id: RUN_B }));

    log.retainRun(RUN_B);

    expect(log.all().map((event) => event.eventId)).toEqual(['b']);
  });

  it('selects only MARKER events', () => {
    const log = new EventLog();
    log.add(eventOf('a', { type: 'MESSAGE' }));
    log.add(eventOf('b', { type: 'BUY' }));
    log.add(eventOf('c'));

    expect(log.markersOf(RUN_A, 'EURUSD').map((event) => event.eventId)).toEqual(['c']);
  });

  it('selects only the markers of the given run', () => {
    const log = new EventLog();
    log.add(eventOf('a', { run_id: RUN_A }));
    log.add(eventOf('b', { run_id: RUN_B }));

    expect(log.markersOf(RUN_B, 'EURUSD').map((event) => event.eventId)).toEqual(['b']);
  });

  it('selects only the markers of the given instrument', () => {
    const log = new EventLog();
    log.add(eventOf('a', { details: { instrument: 'GBPUSD', timeframe: 'M5' } }));
    log.add(eventOf('b', { details: undefined }));
    log.add(eventOf('c'));

    expect(log.markersOf(RUN_A, 'EURUSD').map((event) => event.eventId)).toEqual(['c']);
  });

  it('orders markers by event_time, then by sequence', () => {
    const log = new EventLog();
    log.add(eventOf('late', { event_time: '2026-01-05T00:05:00Z', sequence: 3 }));
    log.add(eventOf('second', { event_time: '2026-01-05T00:00:00Z', sequence: 2 }));
    log.add(eventOf('first', { event_time: '2026-01-05T00:00:00Z', sequence: 1 }));

    expect(log.markersOf(RUN_A, 'EURUSD').map((event) => event.eventId)).toEqual([
      'first',
      'second',
      'late',
    ]);
  });
});
