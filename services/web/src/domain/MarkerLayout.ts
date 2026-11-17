import { CandleSeries } from './CandleSeries';
import { PlacedMarker } from './PlacedMarker';
import { StrategyEvent } from './StrategyEvent';
import { Timeframe } from './Timeframe';

/**
 * Placement rule of ws-protocol.md (D-046), one for every timeframe pair: a marker sits on the chart
 * candle whose interval [open_time, open_time + timeframe) contains the event's event_time. Markers
 * whose candle is not loaded are left out here and appear once the candle is loaded; none is merged.
 */
export class MarkerLayout {
  place(
    markers: readonly StrategyEvent[],
    series: CandleSeries,
    chartTimeframe: Timeframe,
  ): readonly PlacedMarker[] {
    const placed: PlacedMarker[] = [];
    for (const marker of markers) {
      const candle = series.candleOpeningAt(chartTimeframe.candleOpenMs(marker.eventTimeMs));
      if (candle !== undefined) {
        placed.push(new PlacedMarker(marker, candle.openTime, candle.openTimeMs));
      }
    }
    return placed;
  }
}
