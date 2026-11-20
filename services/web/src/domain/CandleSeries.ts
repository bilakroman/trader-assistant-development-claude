import { Candle } from './Candle';

/** Candles of one instrument and timeframe, one version per open_time. */
export class CandleSeries {
  private readonly byOpenTime = new Map<number, Candle>();
  private latestOpenTimeMs = Number.NEGATIVE_INFINITY;
  private highestSequence = 0;

  constructor(
    private readonly instrument: string,
    private timeframe: string,
  ) {}

  /** Applies one version; returns true when the series changed. Other streams are ignored. */
  apply(candle: Candle): boolean {
    if (!candle.belongsTo(this.instrument, this.timeframe)) {
      return false;
    }
    const current = this.byOpenTime.get(candle.openTimeMs);
    if (current !== undefined && !candle.supersedes(current)) {
      return false;
    }
    this.byOpenTime.set(candle.openTimeMs, candle);
    this.latestOpenTimeMs = Math.max(this.latestOpenTimeMs, candle.openTimeMs);
    this.highestSequence = Math.max(this.highestSequence, candle.sequence);
    return true;
  }

  /**
   * True when the candle of this stream is new (its sequence is above every one drawn) yet opens
   * before the latest candle drawn: the replay started again (ws-protocol.md, rewind). A late copy
   * of an older version has a sequence that is not above the drawn ones and is no rewind.
   */
  isRewoundBy(candle: Candle): boolean {
    return (
      candle.belongsTo(this.instrument, this.timeframe) &&
      candle.openTimeMs < this.latestOpenTimeMs &&
      candle.sequence > this.highestSequence
    );
  }

  /** Applies the versions in the given order; returns true when any of them changed the series. */
  applyAll(candles: readonly Candle[]): boolean {
    let changed = false;
    for (const candle of candles) {
      changed = this.apply(candle) || changed;
    }
    return changed;
  }

  /** Drops every candle and, when given, follows another timeframe (a reload starts from nothing). */
  reset(timeframe: string = this.timeframe): void {
    this.byOpenTime.clear();
    this.latestOpenTimeMs = Number.NEGATIVE_INFINITY;
    this.highestSequence = 0;
    this.timeframe = timeframe;
  }

  hasOpenTime(openTimeMs: number): boolean {
    return this.byOpenTime.has(openTimeMs);
  }

  candleOpeningAt(openTimeMs: number): Candle | undefined {
    return this.byOpenTime.get(openTimeMs);
  }

  get size(): number {
    return this.byOpenTime.size;
  }

  /** Candles ordered by open_time ascending. */
  candles(): readonly Candle[] {
    return [...this.byOpenTime.values()].sort((a, b) => a.openTimeMs - b.openTimeMs);
  }
}
