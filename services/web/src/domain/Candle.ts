import { InvalidModelError } from './errors';

export type DataSource = 'synthetic' | 'provider' | 'histdata';

export interface CandleRecord {
  readonly instrument: string;
  readonly timeframe: string;
  readonly open_time: string;
  readonly open: string;
  readonly high: string;
  readonly low: string;
  readonly close: string;
  readonly is_closed: boolean;
  readonly source: string;
  readonly sequence: number;
}

const DECIMAL_PATTERN = /^-?[0-9]+(\.[0-9]+)?$/;
const SOURCES: readonly string[] = ['synthetic', 'provider', 'histdata'];

/** One OHLC candle version. Prices stay decimal strings; the chart edge converts them. */
export class Candle {
  readonly instrument: string;
  readonly timeframe: string;
  readonly openTime: string;
  readonly openTimeMs: number;
  readonly open: string;
  readonly high: string;
  readonly low: string;
  readonly close: string;
  readonly isClosed: boolean;
  readonly source: DataSource;
  readonly sequence: number;

  constructor(record: CandleRecord) {
    const openTimeMs = Date.parse(record.open_time);
    if (Number.isNaN(openTimeMs)) {
      throw new InvalidModelError(`candle open_time is not a timestamp: ${record.open_time}`);
    }
    for (const price of [record.open, record.high, record.low, record.close]) {
      if (!DECIMAL_PATTERN.test(price)) {
        throw new InvalidModelError(`candle price is not a decimal string: ${price}`);
      }
    }
    if (!Number.isInteger(record.sequence) || record.sequence < 1) {
      throw new InvalidModelError(
        `candle sequence must be an integer >= 1: ${String(record.sequence)}`,
      );
    }
    if (!SOURCES.includes(record.source)) {
      throw new InvalidModelError(`candle source is unknown: ${record.source}`);
    }
    this.instrument = record.instrument;
    this.timeframe = record.timeframe;
    this.openTime = record.open_time;
    this.openTimeMs = openTimeMs;
    this.open = record.open;
    this.high = record.high;
    this.low = record.low;
    this.close = record.close;
    this.isClosed = record.is_closed;
    this.source = record.source as DataSource;
    this.sequence = record.sequence;
  }

  /** True when this version replaces `other`: only a strictly higher sequence wins. */
  supersedes(other: Candle): boolean {
    return this.sequence > other.sequence;
  }

  isSynthetic(): boolean {
    return this.source === 'synthetic';
  }

  belongsTo(instrument: string, timeframe: string): boolean {
    return this.instrument === instrument && this.timeframe === timeframe;
  }
}
