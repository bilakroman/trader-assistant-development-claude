import { StrategyEvent } from './StrategyEvent';
import { Timeframe } from './Timeframe';

/** The timeframe whose markers are drawn on every chart. */
const EVERY_CHART_TIMEFRAME = Timeframe.H1.name;

/**
 * Which held events are drawn on the chart's timeframe: an event without a timeframe or with an
 * unknown one and an H1 event are drawn everywhere; any other event only on a chart of its own
 * timeframe.
 */
export class MarkerVisibility {
  isVisible(event: StrategyEvent, chart: Timeframe): boolean {
    const eventTimeframe = event.timeframe;
    return (
      eventTimeframe === null ||
      eventTimeframe === EVERY_CHART_TIMEFRAME ||
      eventTimeframe === chart.name ||
      !Timeframe.isKnown(eventTimeframe)
    );
  }

  filter(events: readonly StrategyEvent[], chart: Timeframe): readonly StrategyEvent[] {
    return events.filter((event) => this.isVisible(event, chart));
  }
}
