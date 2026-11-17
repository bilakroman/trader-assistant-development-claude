import { Clock } from './Clock';
import { InvalidModelError } from './errors';

const DELAY_FACTOR = 3;
const MILLISECONDS_PER_SECOND = 1000;

/** What the freshness indicator shows. */
export class FreshnessReading {
  constructor(
    readonly delayed: boolean,
    readonly ageSeconds: number,
  ) {}

  get label(): 'fresh' | 'delayed' {
    return this.delayed ? 'delayed' : 'fresh';
  }
}

/**
 * Freshness of the chart stream (D-048): delayed when no candle message arrived for more than three
 * update intervals. Before the first message the age counts from the moment the stream was started.
 */
export class DataFreshness {
  private lastUpdateMs: number;

  constructor(
    private readonly updateIntervalMs: number,
    private readonly clock: Clock,
  ) {
    if (!(updateIntervalMs > 0)) {
      throw new InvalidModelError(`update interval must be positive: ${String(updateIntervalMs)}`);
    }
    this.lastUpdateMs = clock.nowMs();
  }

  /** A candle message of the chart's stream arrived. */
  recordUpdate(): void {
    this.lastUpdateMs = this.clock.nowMs();
  }

  /** The stream starts anew (reload, timeframe change); the age counts from now. */
  restart(): void {
    this.lastUpdateMs = this.clock.nowMs();
  }

  reading(): FreshnessReading {
    const ageMs = Math.max(0, this.clock.nowMs() - this.lastUpdateMs);
    return new FreshnessReading(
      ageMs > DELAY_FACTOR * this.updateIntervalMs,
      Math.floor(ageMs / MILLISECONDS_PER_SECOND),
    );
  }
}
