import { Candle } from './Candle';
import { CandleSeries } from './CandleSeries';
import { EventLog } from './EventLog';
import { StrategyEvent } from './StrategyEvent';

const MARKER_TIME_SEPARATOR = ',';

/** Immutable view of what the chart shows: candles ascending and the markers drawn on them. */
export class MarketSnapshot {
  private constructor(
    readonly candles: readonly Candle[],
    readonly markers: readonly StrategyEvent[],
  ) {}

  static empty(): MarketSnapshot {
    return new MarketSnapshot([], []);
  }

  static of(series: CandleSeries, log: EventLog): MarketSnapshot {
    return new MarketSnapshot(series.candles(), log.markersOn(series));
  }

  get candleCount(): number {
    return this.candles.length;
  }

  get markerCount(): number {
    return this.markers.length;
  }

  /** open_time of the last candle, or an empty string when there is none. */
  lastOpenTime(): string {
    return this.candles.at(-1)?.openTime ?? '';
  }

  /** Decimal close of the last candle, or an empty string when there is none. */
  lastClose(): string {
    return this.candles.at(-1)?.close ?? '';
  }

  /** True when the last candle carries synthetic data. */
  isSynthetic(): boolean {
    return this.candles.at(-1)?.isSynthetic() ?? false;
  }

  /** Comma-separated event_time values of the drawn markers, ascending. */
  markerTimes(): string {
    return this.markers.map((marker) => marker.eventTime).join(MARKER_TIME_SEPARATOR);
  }
}
