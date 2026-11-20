import { InvalidPayloadError } from './errors';

/** Narrowing helpers shared by the parsers of this layer. */
export class PayloadReader {
  record(value: unknown, what: string): Record<string, unknown> {
    if (typeof value !== 'object' || value === null || Array.isArray(value)) {
      throw new InvalidPayloadError(`${what} must be an object`);
    }
    return value as Record<string, unknown>;
  }

  array(value: unknown, what: string): readonly unknown[] {
    if (!Array.isArray(value)) {
      throw new InvalidPayloadError(`${what} must be an array`);
    }
    return value as readonly unknown[];
  }

  string(value: unknown, what: string): string {
    if (typeof value !== 'string') {
      throw new InvalidPayloadError(`${what} must be a string`);
    }
    return value;
  }
}
