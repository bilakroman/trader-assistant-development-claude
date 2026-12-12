import { MarkerAppearance } from './MarkerAppearance';
import { StrategyEvent } from './StrategyEvent';

const TOOLTIP_LINE_SEPARATOR = '\n';

/**
 * One drawn marker: the chart candle it is on, how it is drawn, and the event it stands for. A group
 * stands for its first member and lists all of them in the tooltip.
 */
export class PlacedMarker {
  constructor(
    readonly event: StrategyEvent,
    readonly candleOpenTime: string,
    readonly candleOpenTimeMs: number,
    readonly appearance: MarkerAppearance,
    /** What is drawn as, or beside, the marker. */
    readonly label: string,
    readonly tooltip: string,
  ) {}

  /** This marker with a further member of its group: same look, one more tooltip line. */
  joinedBy(member: PlacedMarker): PlacedMarker {
    return new PlacedMarker(
      this.event,
      this.candleOpenTime,
      this.candleOpenTimeMs,
      this.appearance,
      this.label,
      `${this.tooltip}${TOOLTIP_LINE_SEPARATOR}${member.tooltip}`,
    );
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
