import { StrategyEvent } from './StrategyEvent';

/** A marker together with the chart candle it is drawn on. */
export class PlacedMarker {
  constructor(
    readonly event: StrategyEvent,
    readonly candleOpenTime: string,
    readonly candleOpenTimeMs: number,
  ) {}

  /** The label is the candle count carried by the event's text. */
  get label(): string {
    return this.event.text;
  }

  get id(): string {
    return this.event.eventId;
  }
}
