import { readFileSync } from 'node:fs';
import { join } from 'node:path';

import { ValidationError } from '../../../src/domain/errors';
import { Timeframe } from '../../../src/domain/Timeframe';

const CONTRACTS_DIR = process.env['CONTRACTS_DIR'] ?? '/contracts';

function contractTimeframes(): string[] {
  const schema = JSON.parse(
    readFileSync(join(CONTRACTS_DIR, 'schemas', 'common.schema.json'), 'utf8'),
  ) as { $defs: { timeframe: { enum: string[] } } };
  return schema.$defs.timeframe.enum;
}

describe('Timeframe', () => {
  it('accepts exactly the timeframe enum of common.schema.json, in its order', () => {
    expect(Timeframe.codes()).toEqual(contractTimeframes());
  });

  it.each(contractTimeframes())('accepts %s', (code) => {
    expect(Timeframe.of(code).code).toBe(code);
  });

  it('accepts M3', () => {
    expect(Timeframe.of('M3').code).toBe('M3');
  });

  it.each([['M2'], ['H4'], ['m3'], [''], [3], [undefined]])(
    'rejects the unknown value %p',
    (value) => {
      expect(() => Timeframe.of(value)).toThrow(ValidationError);
    },
  );
});
