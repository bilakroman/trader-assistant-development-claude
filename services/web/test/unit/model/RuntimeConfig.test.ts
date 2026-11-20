import { describe, expect, it } from 'vitest';
import { InvalidModelError } from '../../../src/domain/errors';
import { RuntimeConfig } from '../../../src/domain/RuntimeConfig';

const valid = { instrument: 'GBPUSD', update_interval_ms: 200, freshness_floor_ms: 5000 };

describe('RuntimeConfig', () => {
  it('reads the instrument and the timing', () => {
    const config = RuntimeConfig.parse(valid);

    expect(config.instrument).toBe('GBPUSD');
    expect(config.updateIntervalMs).toBe(200);
    expect(config.freshnessFloorMs).toBe(5000);
  });

  it('accepts a floor of zero (generator mode)', () => {
    expect(RuntimeConfig.parse({ ...valid, freshness_floor_ms: 0 }).freshnessFloorMs).toBe(0);
  });

  it('names every key that is missing', () => {
    expect(() => RuntimeConfig.parse({})).toThrow(
      'missing or invalid: instrument, update_interval_ms, freshness_floor_ms',
    );
  });

  it.each([
    { instrument: '' },
    { update_interval_ms: 0 },
    { update_interval_ms: '200' },
    { freshness_floor_ms: -1 },
  ])('rejects an invalid value: %j', (override) => {
    expect(() => RuntimeConfig.parse({ ...valid, ...override })).toThrow(InvalidModelError);
  });
});
