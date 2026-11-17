import { Candle } from './Candle';
import { PlacedMarker } from './PlacedMarker';

const LIST_SEPARATOR = ',';

/** Immutable view of what the chart shows: candles ascending and the markers drawn on them. */
export class MarketSnapshot {
  constructor(
    readonly candles: readonly Candle[],
    readonly markers: readonly PlacedMarker[],
  ) {}

  static empty(): MarketSnapshot {
    return new MarketSnapshot([], []);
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

  /** Comma-separated event_time values of the drawn markers. */
  markerTimes(): string {
    return this.markers.map((marker) => marker.event.eventTime).join(LIST_SEPARATOR);
  }

  /** Comma-separated open_time of the chart candle each drawn marker sits on, in marker order. */
  markerCandleTimes(): string {
    return this.markers.map((marker) => marker.candleOpenTime).join(LIST_SEPARATOR);
  }

  /** Comma-separated labels of the drawn markers, in marker order. */
  markerLabels(): string {
    return this.markers.map((marker) => marker.label).join(LIST_SEPARATOR);
  }
}
