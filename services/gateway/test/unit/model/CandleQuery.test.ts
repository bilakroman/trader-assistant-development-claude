import { CandleQuery } from '../../../src/domain/CandleQuery';
import { ValidationError } from '../../../src/domain/errors';

const VALID = { instrument: 'EURUSD', timeframe: 'M1' };

describe('CandleQuery', () => {
  it('accepts H1 and an instrument other than EURUSD', () => {
    const query = CandleQuery.parse({ instrument: 'XAUUSD', timeframe: 'H1' });

    expect(query.toQueryString()).toBe('instrument=XAUUSD&timeframe=H1');
  });

  it('forwards only the parameters the client sent', () => {
    const query = CandleQuery.parse({ ...VALID, from: '2026-01-05T00:00:00Z', limit: '50' });

    expect(query.toQueryString()).toBe(
      'instrument=EURUSD&timeframe=M1&from=2026-01-05T00%3A00%3A00Z&limit=50',
    );
  });

  it('accepts M3', () => {
    const query = CandleQuery.parse({ instrument: 'EURUSD', timeframe: 'M3' });

    expect(query.toQueryString()).toBe('instrument=EURUSD&timeframe=M3');
  });

  it.each([
    ['missing instrument', { timeframe: 'M1' }],
    ['lowercase instrument', { instrument: 'eurusd', timeframe: 'M1' }],
    ['missing timeframe', { instrument: 'EURUSD' }],
    ['unknown timeframe', { instrument: 'EURUSD', timeframe: 'H4' }],
    ['timeframe M2, not in the contract', { instrument: 'EURUSD', timeframe: 'M2' }],
    ['repeated instrument', { instrument: ['EURUSD', 'GBPUSD'], timeframe: 'M1' }],
    ['from without Z', { ...VALID, from: '2026-01-05T00:00:00+01:00' }],
    ['impossible date', { ...VALID, to: '2026-02-30T00:00:00Z' }],
    ['limit zero', { ...VALID, limit: '0' }],
    ['limit too large', { ...VALID, limit: '1001' }],
    ['limit not an integer', { ...VALID, limit: '1.5' }],
  ])('rejects %s', (_name, raw) => {
    expect(() => CandleQuery.parse(raw)).toThrow(ValidationError);
  });

  it('accepts the limit bounds', () => {
    expect(() => CandleQuery.parse({ ...VALID, limit: '1' })).not.toThrow();
    expect(() => CandleQuery.parse({ ...VALID, limit: '1000' })).not.toThrow();
  });
});
