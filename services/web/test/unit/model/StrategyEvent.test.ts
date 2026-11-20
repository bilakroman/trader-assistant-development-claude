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
