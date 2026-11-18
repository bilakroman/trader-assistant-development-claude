import { describe, expect, it } from 'vitest';
import { DataFreshness } from '../../../src/domain/DataFreshness';
import { InvalidModelError } from '../../../src/domain/errors';
import { FakeClock } from '../../support/Doubles';

const INTERVAL_MS = 500;

const setup = () => {
  const clock = new FakeClock();
  return { clock, freshness: new DataFreshness(INTERVAL_MS, clock) };
};

describe('DataFreshness', () => {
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
    expect(() => new DataFreshness(0, new FakeClock())).toThrow(InvalidModelError);
  });
});
