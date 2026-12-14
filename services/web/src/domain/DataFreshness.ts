import { Clock } from './Clock';
import { InvalidModelError } from './errors';
import { SourceState } from './SourceState';

const DELAY_FACTOR = 3;
const MILLISECONDS_PER_SECOND = 1000;
const MAX_REFRESH_INTERVAL_MS = 1000;
const REFRESH_INTERVALS_PER_UPDATE = 2;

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
 * Freshness of the chart stream (D-048, design-i3.md): delayed when no candle message arrived for
 * more than max(floor, three update intervals). Before the first message the age counts from the
 * moment the stream was started. While the replay is paused or once it has finished nothing is
 * expected: the reading is fresh and its age stays where it was when this became known. After a
 * resume the age counts from the moment the resume became known. A replay that is silent is not
 * reported delayed before the source has been read again, because it may just have finished.
 */
export class DataFreshness {
  private lastUpdateMs: number;
  private lastSourceCheckMs: number | null = null;
  private replay = false;
  private paused = false;
  private frozenAgeSeconds: number | null = null;

  constructor(
    private readonly updateIntervalMs: number,
    private readonly floorMs: number,
    private readonly clock: Clock,
  ) {
    if (!(updateIntervalMs > 0)) {
      throw new InvalidModelError(`update interval must be positive: ${String(updateIntervalMs)}`);
    }
    if (!(floorMs >= 0)) {
      throw new InvalidModelError(`freshness floor must not be negative: ${String(floorMs)}`);
    }
    this.lastUpdateMs = clock.nowMs();
  }

  /** A candle message of the chart's stream arrived. */
  recordUpdate(): void {
    this.lastUpdateMs = this.clock.nowMs();
  }

  /** The stream starts anew (reload, timeframe change, rewind); the age counts from now. */
  restart(): void {
    this.lastUpdateMs = this.clock.nowMs();
  }

  /** The source was read: remember whether the replay is paused or over. */
  observeSource(source: SourceState): void {
    this.lastSourceCheckMs = this.clock.nowMs();
    this.replay = source.isReplay();
    if (source.isPaused() || source.isFinished()) {
      this.frozenAgeSeconds ??= this.ageSeconds();
    } else {
      if (this.paused) {
        this.restart();
      }
      this.frozenAgeSeconds = null;
    }
    this.paused = source.isPaused();
  }

  /** True when the stream is silent beyond the threshold in a replay whose state is not known since. */
  needsSourceCheck(): boolean {
    return this.frozenAgeSeconds === null && this.replay && this.silent() && this.unverified();
  }

  /**
   * How often the page must take a reading. The label turns `delayed` after three update intervals
   * of silence and must be shown within four (AC-I2-21 b), so a reading every half interval keeps
   * the label inside the window; slow streams still refresh the age every second.
   */
  refreshIntervalMs(): number {
    return Math.min(MAX_REFRESH_INTERVAL_MS, this.updateIntervalMs / REFRESH_INTERVALS_PER_UPDATE);
  }

  reading(): FreshnessReading {
    if (this.frozenAgeSeconds !== null) {
      return new FreshnessReading(false, this.frozenAgeSeconds);
    }
    const delayed = this.silent() && !(this.replay && this.unverified());
    return new FreshnessReading(delayed, this.ageSeconds());
  }

  private silent(): boolean {
    return this.ageMs() > Math.max(this.floorMs, DELAY_FACTOR * this.updateIntervalMs);
  }

  private unverified(): boolean {
    return this.lastSourceCheckMs === null || this.lastSourceCheckMs <= this.lastUpdateMs;
  }

  private ageMs(): number {
    return Math.max(0, this.clock.nowMs() - this.lastUpdateMs);
  }

  private ageSeconds(): number {
    return Math.floor(this.ageMs() / MILLISECONDS_PER_SECOND);
  }
}
