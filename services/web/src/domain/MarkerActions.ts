import { StrategyEvent } from './StrategyEvent';

/**
 * The marker actions of ws-protocol.md ("Marker actions"): the events of a run in the order of
 * sequence become the events that are drawn. A MARKER event with a marker_action acts on the marker
 * named by its marker_id; every other event is drawn on its own.
 */
export class MarkerActions {
  /** The events to draw, ordered by the event_time of their place, then by sequence. */
  visible(eventsBySequence: readonly StrategyEvent[]): readonly StrategyEvent[] {
    const drawn = new Map<string, StrategyEvent>();
    for (const event of eventsBySequence) {
      this.apply(drawn, event);
    }
    return [...drawn.values()].sort(
      (a, b) => a.eventTimeMs - b.eventTimeMs || a.sequence - b.sequence,
    );
  }

  private apply(drawn: Map<string, StrategyEvent>, event: StrategyEvent): void {
    const markerId = event.markerId;
    const action = event.type === 'MARKER' ? event.markerAction : null;
    if (action === null || markerId === null) {
      drawn.set(`event:${event.eventId}`, event);
      return;
    }
    const key = `marker:${markerId}`;
    const placing = drawn.get(key);
    if (action === 'create') {
      drawn.delete(key);
      drawn.set(key, event);
    } else if (placing !== undefined && action === 'update') {
      drawn.set(key, event.placedAs(placing));
    } else if (placing !== undefined) {
      drawn.delete(key);
    }
  }
}
