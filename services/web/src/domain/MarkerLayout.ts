import { Candle } from './Candle';
import { CandleSeries } from './CandleSeries';
import { MarkerAppearance } from './MarkerAppearance';
import { PlacedMarker } from './PlacedMarker';
import { StrategyEvent } from './StrategyEvent';
import { Timeframe } from './Timeframe';

const APPEARANCES: ReadonlyMap<string, MarkerAppearance> = new Map([
  ['BUY', MarkerAppearance.BUY],
  ['SELL', MarkerAppearance.SELL],
  ['MESSAGE', MarkerAppearance.MESSAGE],
]);
const MARKER_TYPE = 'MARKER';
const PRICE_TYPES: readonly string[] = ['BUY', 'SELL'];
const PRICE_DETAILS: readonly string[] = ['price', 'stop_loss', 'take_profit'];
const TOOLTIP_SEPARATOR = ', ';

/**
 * Placement rule of ws-protocol.md (D-046), one for every timeframe pair: an event sits on the chart
 * candle whose interval [open_time, open_time + timeframe) contains its event_time, whatever its
 * type. A MARKER is drawn by its presentation fields, the other types by their type. Events whose
 * candle is not loaded are left out here and appear once the candle is loaded. Only the MARKER
 * events of one group (same candle, position and group code) are merged into one marker.
 */
export class MarkerLayout {
  /** `events` in the order in which markers, and the members of a group, are listed. */
  place(
    events: readonly StrategyEvent[],
    series: CandleSeries,
    chartTimeframe: Timeframe,
  ): readonly PlacedMarker[] {
    const drawn = new Map<string, PlacedMarker>();
    for (const event of events) {
      const candle = series.candleOpeningAt(chartTimeframe.candleOpenMs(event.eventTimeMs));
      if (candle === undefined) {
        continue;
      }
      const marker =
        event.type === MARKER_TYPE ? this.markerOn(event, candle) : this.signOn(event, candle);
      const key = this.keyOf(marker);
      const group = drawn.get(key);
      drawn.set(key, group === undefined ? marker : group.joinedBy(marker));
    }
    return [...drawn.values()];
  }

  /** Markers with the same key are shown as one; only a grouped MARKER shares its key. */
  private keyOf(marker: PlacedMarker): string {
    const group = marker.type === MARKER_TYPE ? marker.event.presentation.group : null;
    return group === null
      ? JSON.stringify([marker.id])
      : JSON.stringify([marker.candleOpenTimeMs, marker.appearance.side, group]);
  }

  private markerOn(event: StrategyEvent, candle: Candle): PlacedMarker {
    const { side, colour, label } = event.presentation;
    return new PlacedMarker(
      event,
      candle.openTime,
      candle.openTimeMs,
      MarkerAppearance.marker(side, colour),
      label,
      event.labelledText,
    );
  }

  private signOn(event: StrategyEvent, candle: Candle): PlacedMarker {
    return new PlacedMarker(
      event,
      candle.openTime,
      candle.openTimeMs,
      APPEARANCES.get(event.type) ?? MarkerAppearance.UNKNOWN,
      event.labelledText,
      this.tooltipOf(event),
    );
  }

  /** The text, and for BUY and SELL the price with stop loss and take profit when the event has them. */
  private tooltipOf(event: StrategyEvent): string {
    if (!PRICE_TYPES.includes(event.type)) {
      return event.labelledText;
    }
    const prices = PRICE_DETAILS.flatMap((name) => {
      const value = event.details[name];
      return typeof value === 'string' || typeof value === 'number'
        ? [`${name}: ${String(value)}`]
        : [];
    });
    return [event.labelledText, ...prices].join(TOOLTIP_SEPARATOR);
  }
}
