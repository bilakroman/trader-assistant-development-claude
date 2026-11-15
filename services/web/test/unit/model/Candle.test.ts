import { describe, expect, it } from 'vitest';
import { Candle } from '../../../src/domain/Candle';
import { InvalidModelError } from '../../../src/domain/errors';
import { Fixtures } from '../../support/fixtures';

describe('Candle', () => {
  it('keeps prices as the decimal strings it received', () => {
    const candle = new Candle(Fixtures.candle({ close: '1.08550' }));

    expect(candle.close).toBe('1.08550');
  });

  it('rejects a price that is not a decimal string', () => {
    expect(() => new Candle(Fixtures.candle({ close: '1e-3' }))).toThrow(InvalidModelError);
  });

  it('rejects an unparseable open_time', () => {
    expect(() => new Candle(Fixtures.candle({ open_time: 'yesterday' }))).toThrow(
      InvalidModelError,
    );
  });

  it('rejects a sequence below 1', () => {
    expect(() => new Candle(Fixtures.candle({ sequence: 0 }))).toThrow(InvalidModelError);
  });

  it('rejects an unknown source', () => {
    expect(() => new Candle(Fixtures.candle({ source: 'rumour' }))).toThrow(InvalidModelError);
  });

  it('supersedes another version only with a strictly higher sequence', () => {
    const older = new Candle(Fixtures.candle({ sequence: 2 }));

    expect(new Candle(Fixtures.candle({ sequence: 3 })).supersedes(older)).toBe(true);
    expect(new Candle(Fixtures.candle({ sequence: 2 })).supersedes(older)).toBe(false);
    expect(new Candle(Fixtures.candle({ sequence: 1 })).supersedes(older)).toBe(false);
  });

  it('knows whether it carries synthetic data', () => {
    expect(new Candle(Fixtures.candle({ source: 'synthetic' })).isSynthetic()).toBe(true);
    expect(new Candle(Fixtures.candle({ source: 'provider' })).isSynthetic()).toBe(false);
  });

  it('belongs to one instrument and timeframe', () => {
    const candle = new Candle(Fixtures.candle());

    expect(candle.belongsTo('EURUSD', 'M1')).toBe(true);
    expect(candle.belongsTo('EURUSD', 'M5')).toBe(false);
    expect(candle.belongsTo('GBPUSD', 'M1')).toBe(false);
  });
});
