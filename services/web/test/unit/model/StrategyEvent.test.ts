import { describe, expect, it } from 'vitest';
import { InvalidModelError } from '../../../src/domain/errors';
import { StrategyEvent } from '../../../src/domain/StrategyEvent';
import { Fixtures } from '../../support/fixtures';

describe('StrategyEvent', () => {
  it('keeps the type of any event, also an unknown one', () => {
    expect(new StrategyEvent(Fixtures.event({ type: 'FUTURE_TYPE' })).type).toBe('FUTURE_TYPE');
  });

  it('preserves unknown details', () => {
    const event = new StrategyEvent(
      Fixtures.event({ details: { instrument: 'EURUSD', extra: 1 } }),
    );

    expect(event.details).toEqual({ instrument: 'EURUSD', extra: 1 });
  });

  it('rejects an unparseable event_time', () => {
    expect(() => new StrategyEvent(Fixtures.event({ event_time: 'later' }))).toThrow(
      InvalidModelError,
    );
  });

  it('rejects an empty event_id', () => {
    expect(() => new StrategyEvent(Fixtures.event({ event_id: '' }))).toThrow(InvalidModelError);
  });
});

describe('StrategyEvent, timeframe and marker details', () => {
  const withDetails = (details: Record<string, unknown>): StrategyEvent =>
    new StrategyEvent(Fixtures.event({ content: { text: 'level' }, details }));

  it('names its timeframe in the labelled text', () => {
    expect(withDetails({ timeframe: 'H1' }).labelledText).toBe('level (H1)');
  });

  it('shows the text alone when no timeframe is named', () => {
    expect(withDetails({}).labelledText).toBe('level');
    expect(withDetails({ timeframe: 5 }).timeframe).toBeNull();
  });

  it('reads marker_id and marker_action, and ignores unknown actions', () => {
    const event = withDetails({ marker_id: 'm1', marker_action: 'update' });

    expect([event.markerId, event.markerAction]).toEqual(['m1', 'update']);
    expect(withDetails({ marker_action: 'move' }).markerAction).toBeNull();
    expect(withDetails({}).markerId).toBeNull();
  });

  it('placedAs takes the identity and time of the placing event and keeps its own text', () => {
    const placing = new StrategyEvent(
      Fixtures.event({ event_id: 'create', event_time: '2026-01-05T00:10:00Z', sequence: 1 }),
    );
    const update = new StrategyEvent(
      Fixtures.event({
        event_id: 'update',
        event_time: '2026-01-05T00:50:00Z',
        sequence: 2,
        content: { text: 'changed' },
      }),
    );

    const placed = update.placedAs(placing);

    expect([placed.eventId, placed.eventTime, placed.sequence, placed.text]).toEqual([
      'create',
      '2026-01-05T00:10:00Z',
      2,
      'changed',
    ]);
  });
});
