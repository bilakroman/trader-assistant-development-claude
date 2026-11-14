import { Candle } from './Candle';

/** Candles of one instrument and timeframe, one version per open_time. */
export class CandleSeries {
  private readonly byOpenTime = new Map<number, Candle>();

  constructor(
    private readonly instrument: string,
    private readonly timeframe: string,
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
    return true;
  }

  /** Applies the versions in the given order; returns true when any of them changed the series. */
  applyAll(candles: readonly Candle[]): boolean {
    let changed = false;
    for (const candle of candles) {
      changed = this.apply(candle) || changed;
    }
    return changed;
  }

  hasOpenTime(openTimeMs: number): boolean {
    return this.byOpenTime.has(openTimeMs);
  }

  get size(): number {
    return this.byOpenTime.size;
  }

  /** Candles ordered by open_time ascending. */
  candles(): readonly Candle[] {
    return [...this.byOpenTime.values()].sort((a, b) => a.openTimeMs - b.openTimeMs);
  }
}
