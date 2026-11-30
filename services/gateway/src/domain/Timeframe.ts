import { ValidationError } from './errors';

/** The timeframe enum of common.schema.json, in contract order; a unit test keeps it equal to the contract. */
const TIMEFRAME_CODES = ['M1', 'M3', 'M5', 'M15', 'H1'] as const;

/** Candle duration (common.schema.json). */
export class Timeframe {
  private constructor(readonly code: string) {}

  static of(value: unknown): Timeframe {
    if (typeof value !== 'string' || !(TIMEFRAME_CODES as readonly string[]).includes(value)) {
      throw new ValidationError(`timeframe must be one of ${TIMEFRAME_CODES.join(', ')}`);
    }
    return new Timeframe(value);
  }

  /** Every accepted code, in contract order. */
  static codes(): readonly string[] {
    return TIMEFRAME_CODES;
  }
}
