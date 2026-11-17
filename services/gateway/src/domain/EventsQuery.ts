import { ValidationError } from './errors';

const MIN_LIMIT = 1;
const MAX_LIMIT = 1000;
const INTEGER_PATTERN = /^\d{1,9}$/;

/** Validated query of GET /api/v1/runs/{run_id}/events (gateway.openapi.yaml). */
export class EventsQuery {
  private constructor(
    private readonly afterSequence: number | undefined,
    private readonly limit: number | undefined,
  ) {}

  /** Throws ValidationError naming the first invalid parameter. */
  static parse(raw: Readonly<Record<string, unknown>>): EventsQuery {
    const afterSequence = EventsQuery.integer(
      raw['after_sequence'],
      'after_sequence',
      0,
      Number.MAX_SAFE_INTEGER,
    );
    const limit = EventsQuery.integer(raw['limit'], 'limit', MIN_LIMIT, MAX_LIMIT);
    return new EventsQuery(afterSequence, limit);
  }

  /** Only the parameters the client sent are forwarded. */
  toQueryString(): string {
    const parameters = new URLSearchParams();
    if (this.afterSequence !== undefined) {
      parameters.set('after_sequence', String(this.afterSequence));
    }
    if (this.limit !== undefined) {
      parameters.set('limit', String(this.limit));
    }
    return parameters.toString();
  }

  private static integer(
    value: unknown,
    name: string,
    min: number,
    max: number,
  ): number | undefined {
    if (value === undefined) {
      return undefined;
    }
    const message = `${name} must be an integer from ${String(min)} to ${String(max)}`;
    if (typeof value !== 'string' || !INTEGER_PATTERN.test(value)) {
      throw new ValidationError(message);
    }
    const number = Number(value);
    if (number < min || number > max) {
      throw new ValidationError(message);
    }
    return number;
  }
}
