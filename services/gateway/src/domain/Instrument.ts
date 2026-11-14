import { ValidationError } from './errors';

const INSTRUMENT_PATTERN = /^[A-Z0-9]{3,12}$/;

/** Instrument code such as EURUSD (common.schema.json). */
export class Instrument {
  private constructor(readonly code: string) {}

  static of(value: unknown): Instrument {
    if (typeof value !== 'string' || !INSTRUMENT_PATTERN.test(value)) {
      throw new ValidationError('instrument must match ^[A-Z0-9]{3,12}$');
    }
    return new Instrument(value);
  }
}
