import { StrategyEvent } from './StrategyEvent';

/** Strategy events received, deduplicated by event_id, in order of arrival. */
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

  /** Forgets every event (a reload starts from nothing). */
  reset(): void {
    this.byEventId.clear();
  }

  /** Forgets the events of every other run: a new latest run replaces the previous run's markers. */
  retainRun(runId: string): void {
    for (const [eventId, event] of this.byEventId) {
      if (!event.belongsToRun(runId)) {
        this.byEventId.delete(eventId);
      }
    }
  }

  get size(): number {
    return this.byEventId.size;
  }

  all(): readonly StrategyEvent[] {
    return [...this.byEventId.values()];
  }

  /** MARKER events of one run on one instrument, ordered by event_time then sequence. */
  markersOf(runId: string, instrument: string): readonly StrategyEvent[] {
    return this.all()
      .filter(
        (event) => event.isMarker() && event.belongsToRun(runId) && event.concerns(instrument),
      )
      .sort((a, b) => a.eventTimeMs - b.eventTimeMs || a.sequence - b.sequence);
  }
}
