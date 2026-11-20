import { MarkerAppearance } from './MarkerAppearance';
import { StrategyEvent } from './StrategyEvent';

/** An event together with the chart candle it is drawn on and how it is drawn. */
export class PlacedMarker {
  constructor(
    readonly event: StrategyEvent,
    readonly candleOpenTime: string,
    readonly candleOpenTimeMs: number,
    readonly appearance: MarkerAppearance,
    readonly tooltip: string,
  ) {}

  /** The label is the text carried by the event's content. */
  get label(): string {
    return this.event.text;
  }

  get id(): string {
    return this.event.eventId;
  }

  get type(): string {
    return this.event.type;
  }
}
