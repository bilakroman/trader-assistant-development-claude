import { ValidationError } from './errors';

const TIMEFRAME_CODES = ['M1', 'M5', 'M15', 'H1'] as const;

/** Candle duration (common.schema.json). */
export class Timeframe {
  private constructor(readonly code: string) {}

  static of(value: unknown): Timeframe {
    if (typeof value !== 'string' || !(TIMEFRAME_CODES as readonly string[]).includes(value)) {
      throw new ValidationError(`timeframe must be one of ${TIMEFRAME_CODES.join(', ')}`);
    }
    return new Timeframe(value);
  }
}
