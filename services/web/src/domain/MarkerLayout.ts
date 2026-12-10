import { CandleSeries } from './CandleSeries';
import { MarkerAppearance } from './MarkerAppearance';
import { PlacedMarker } from './PlacedMarker';
import { StrategyEvent } from './StrategyEvent';
import { Timeframe } from './Timeframe';

const APPEARANCES: ReadonlyMap<string, MarkerAppearance> = new Map([
  ['BUY', MarkerAppearance.BUY],
  ['SELL', MarkerAppearance.SELL],
  ['MARKER', MarkerAppearance.MARKER],
  ['MESSAGE', MarkerAppearance.MESSAGE],
]);
const PRICE_TYPES: readonly string[] = ['BUY', 'SELL'];
const PRICE_DETAILS: readonly string[] = ['price', 'stop_loss', 'take_profit'];
const TOOLTIP_SEPARATOR = ', ';

/**
 * Placement rule of ws-protocol.md (D-046), one for every timeframe pair: an event sits on the chart
 * candle whose interval [open_time, open_time + timeframe) contains its event_time, whatever its
 * type. Its side, shape and colour follow the type ("Event types"). Events whose candle is not
 * loaded are left out here and appear once the candle is loaded; none is merged.
 */
export class MarkerLayout {
  place(
    events: readonly StrategyEvent[],
    series: CandleSeries,
    chartTimeframe: Timeframe,
  ): readonly PlacedMarker[] {
    const placed: PlacedMarker[] = [];
    for (const event of events) {
      const candle = series.candleOpeningAt(chartTimeframe.candleOpenMs(event.eventTimeMs));
      if (candle !== undefined) {
        placed.push(
          new PlacedMarker(
            event,
            candle.openTime,
            candle.openTimeMs,
            APPEARANCES.get(event.type) ?? MarkerAppearance.UNKNOWN,
            this.tooltipOf(event),
          ),
        );
      }
    }
    return placed;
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
