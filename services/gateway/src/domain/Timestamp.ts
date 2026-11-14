import { ValidationError } from './errors';

const TIMESTAMP_PATTERN =
  /^(\d{4})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])T([01]\d|2[0-3]):[0-5]\d:[0-5]\d(\.\d+)?Z$/;
const DATE_PART_LENGTH = 10;

/** UTC instant in RFC 3339 with the Z suffix (common.schema.json). */
export class Timestamp {
  private constructor(readonly text: string) {}

  static of(value: unknown, name: string): Timestamp {
    if (typeof value !== 'string' || !TIMESTAMP_PATTERN.test(value)) {
      throw new ValidationError(`${name} must be an RFC 3339 UTC timestamp ending in Z`);
    }
    const parsed = new Date(value);
    const datePart = value.slice(0, DATE_PART_LENGTH);
    if (
      Number.isNaN(parsed.getTime()) ||
      parsed.toISOString().slice(0, DATE_PART_LENGTH) !== datePart
    ) {
      throw new ValidationError(`${name} is not a valid calendar instant`);
    }
    return new Timestamp(value);
  }
}
