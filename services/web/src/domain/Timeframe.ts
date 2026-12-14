import { InvalidModelError } from './errors';

const MILLISECONDS_PER_MINUTE = 60_000;
const MINUTES_PER_HOUR = 60;

/** A chart or run timeframe of contracts/schemas/common.schema.json. Candles sit on the UTC grid. */
export class Timeframe {
  static readonly M1 = new Timeframe('M1', MILLISECONDS_PER_MINUTE);
  static readonly M3 = new Timeframe('M3', 3 * MILLISECONDS_PER_MINUTE);
  static readonly M5 = new Timeframe('M5', 5 * MILLISECONDS_PER_MINUTE);
  static readonly M15 = new Timeframe('M15', 15 * MILLISECONDS_PER_MINUTE);
  static readonly H1 = new Timeframe('H1', MINUTES_PER_HOUR * MILLISECONDS_PER_MINUTE);

  private constructor(
    readonly name: string,
    readonly durationMs: number,
  ) {}

  static all(): readonly Timeframe[] {
    return [Timeframe.M1, Timeframe.M3, Timeframe.M5, Timeframe.M15, Timeframe.H1];
  }

  static isKnown(name: string): boolean {
    return Timeframe.all().some((timeframe) => timeframe.name === name);
  }

  /** Fails fast on a name the contract does not define. */
  static parse(name: string): Timeframe {
    const found = Timeframe.all().find((timeframe) => timeframe.name === name);
    if (found === undefined) {
      throw new InvalidModelError(`unknown timeframe: ${name}`);
    }
    return found;
  }

  /** open_time of the candle of this timeframe whose interval contains the instant. */
  candleOpenMs(instantMs: number): number {
    return instantMs - (((instantMs % this.durationMs) + this.durationMs) % this.durationMs);
  }

  equals(other: Timeframe): boolean {
    return this.name === other.name;
  }
}
