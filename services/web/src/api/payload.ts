import { InvalidPayloadError } from './errors';

/** Narrowing helper shared by the parsers of this layer. */
export class PayloadReader {
  record(value: unknown, what: string): Record<string, unknown> {
    if (typeof value !== 'object' || value === null || Array.isArray(value)) {
      throw new InvalidPayloadError(`${what} must be an object`);
    }
    return value as Record<string, unknown>;
  }
}
