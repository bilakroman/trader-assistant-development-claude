import { CandleSeries } from './CandleSeries';
import { StrategyEvent } from './StrategyEvent';

/** Every strategy event received, deduplicated by event_id, in order of arrival. */
export class EventLog {
  private readonly byEventId = new Map<string, StrategyEvent>();

  /** Keeps the event unless its event_id is known; returns true when it was new. */
  add(event: StrategyEvent): boolean {
    if (this.byEventId.has(event.eventId)) {
      return false;
    }
    this.byEventId.set(event.eventId, event);
    return true;
  }

  get size(): number {
    return this.byEventId.size;
  }

  all(): readonly StrategyEvent[] {
    return [...this.byEventId.values()];
  }

  /** MARKER events that sit on a candle of the series, ordered by event_time ascending. */
  markersOn(series: CandleSeries): readonly StrategyEvent[] {
    return this.all()
      .filter((event) => event.isMarker() && series.hasOpenTime(event.eventTimeMs))
      .sort((a, b) => a.eventTimeMs - b.eventTimeMs);
  }
}
