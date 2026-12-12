import { StrategyEvent } from './StrategyEvent';

/** A marker on the chart: what it shows now, and the sequence of the event that created it. */
interface DrawnMarker {
  readonly event: StrategyEvent;
  readonly createdSequence: number;
}

/**
 * The marker actions of ws-protocol.md ("Marker actions"): the events of a run in the order of
 * sequence become the events that are drawn. A MARKER event with a marker_action acts on the marker
 * named by its marker_id; every other event is drawn on its own.
 */
export class MarkerActions {
  /** The events to draw, ordered by the event_time of their place, then by creating sequence. */
  visible(eventsBySequence: readonly StrategyEvent[]): readonly StrategyEvent[] {
    const drawn = new Map<string, DrawnMarker>();
    for (const event of eventsBySequence) {
      this.apply(drawn, event);
    }
    return [...drawn.values()]
      .sort(
        (a, b) =>
          a.event.eventTimeMs - b.event.eventTimeMs || a.createdSequence - b.createdSequence,
      )
      .map((marker) => marker.event);
  }

  private apply(drawn: Map<string, DrawnMarker>, event: StrategyEvent): void {
    const markerId = event.markerId;
    const action = event.type === 'MARKER' ? event.markerAction : null;
    const created = { event, createdSequence: event.sequence };
    if (action === null || markerId === null) {
      drawn.set(`event:${event.eventId}`, created);
      return;
    }
    const key = `marker:${markerId}`;
    const placing = drawn.get(key);
    if (action === 'create') {
      drawn.set(key, created);
    } else if (placing !== undefined && action === 'update') {
      drawn.set(key, {
        event: event.placedAs(placing.event),
        createdSequence: placing.createdSequence,
      });
    } else if (placing !== undefined) {
      drawn.delete(key);
    }
  }
}
