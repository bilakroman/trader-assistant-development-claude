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

  /** The text of the event's content followed by the timeframe it relates to. */
  get label(): string {
    return this.event.labelledText;
  }

  /** The text of the event's content alone. */
  get text(): string {
    return this.event.text;
  }

  /** The timeframe the event relates to, or an empty string when it names none. */
  get timeframe(): string {
    return this.event.timeframe ?? '';
  }

  get id(): string {
    return this.event.eventId;
  }

  get type(): string {
    return this.event.type;
  }
}
