import { ValidationError } from './errors';
import { Instrument } from './Instrument';
import { Timeframe } from './Timeframe';
import { Timestamp } from './Timestamp';

const MIN_LIMIT = 1;
const MAX_LIMIT = 1000;
const INTEGER_PATTERN = /^\d{1,6}$/;

/** Validated query of GET /api/v1/candles (gateway.openapi.yaml). */
export class CandleQuery {
  private constructor(
    private readonly instrument: Instrument,
    private readonly timeframe: Timeframe,
    private readonly from: Timestamp | undefined,
    private readonly to: Timestamp | undefined,
    private readonly limit: number | undefined,
  ) {}

  /** Throws ValidationError naming the first invalid parameter. */
  static parse(raw: Readonly<Record<string, unknown>>): CandleQuery {
    const instrument = Instrument.of(raw['instrument']);
    const timeframe = Timeframe.of(raw['timeframe']);
    const from = raw['from'] === undefined ? undefined : Timestamp.of(raw['from'], 'from');
    const to = raw['to'] === undefined ? undefined : Timestamp.of(raw['to'], 'to');
    return new CandleQuery(instrument, timeframe, from, to, CandleQuery.parseLimit(raw['limit']));
  }

  /** Query string for the upstream request; only parameters the client sent are forwarded. */
  toQueryString(): string {
    const parameters = new URLSearchParams();
    parameters.set('instrument', this.instrument.code);
    parameters.set('timeframe', this.timeframe.code);
    if (this.from !== undefined) {
      parameters.set('from', this.from.text);
    }
    if (this.to !== undefined) {
      parameters.set('to', this.to.text);
    }
    if (this.limit !== undefined) {
      parameters.set('limit', String(this.limit));
    }
    return parameters.toString();
  }

  private static parseLimit(value: unknown): number | undefined {
    if (value === undefined) {
      return undefined;
    }
    if (typeof value !== 'string' || !INTEGER_PATTERN.test(value)) {
      throw new ValidationError(
        `limit must be an integer from ${String(MIN_LIMIT)} to ${String(MAX_LIMIT)}`,
      );
    }
    const limit = Number(value);
    if (limit < MIN_LIMIT || limit > MAX_LIMIT) {
      throw new ValidationError(
        `limit must be an integer from ${String(MIN_LIMIT)} to ${String(MAX_LIMIT)}`,
      );
    }
    return limit;
  }
}
