import { JsonLineLogger } from '../../../src/adapters/JsonLineLogger';

const NOW = new Date('2026-01-05T00:00:00.000Z');

describe('JsonLineLogger', () => {
  it('writes one JSON line with the mandatory fields and the extra fields', () => {
    const lines: string[] = [];
    const logger = new JsonLineLogger(
      'info',
      (line) => lines.push(line),
      () => NOW,
    );

    logger.info('hello', { correlation_id: 'abc' });

    expect(lines).toHaveLength(1);
    expect(lines[0]?.endsWith('\n')).toBe(true);
    expect(JSON.parse(lines[0] ?? '')).toEqual({
      timestamp: '2026-01-05T00:00:00.000Z',
      level: 'info',
      service: 'gateway',
      message: 'hello',
      correlation_id: 'abc',
    });
  });

  it('drops lines below the threshold', () => {
    const lines: string[] = [];
    const logger = new JsonLineLogger(
      'warn',
      (line) => lines.push(line),
      () => NOW,
    );

    logger.debug('a');
    logger.info('b');
    logger.warn('c');
    logger.error('d');

    expect(lines.map((line) => (JSON.parse(line) as { level: string }).level)).toEqual([
      'warn',
      'error',
    ]);
  });
});
