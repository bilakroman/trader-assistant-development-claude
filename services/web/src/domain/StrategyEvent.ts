import { InvalidModelError } from './errors';
import { MarkerPresentation } from './MarkerPresentation';

export type MarkerActionName = 'create' | 'update' | 'hide';
const MARKER_ACTIONS: readonly MarkerActionName[] = ['create', 'update', 'hide'];

export interface StrategyEventRecord {
  readonly event_id: string;
  readonly run_id: string;
  readonly strategy_id: string;
  readonly sequence: number;
  readonly event_time: string;
  readonly type: string;
  readonly content: { readonly text: string };
  readonly details?: Readonly<Record<string, unknown>>;
}

/** An immutable event produced by a strategy run. Unknown details are preserved. */
export class StrategyEvent {
  readonly eventId: string;
  readonly runId: string;
  readonly strategyId: string;
  readonly sequence: number;
  readonly eventTime: string;
  readonly eventTimeMs: number;
  readonly type: string;
  readonly text: string;
  readonly details: Readonly<Record<string, unknown>>;

  constructor(record: StrategyEventRecord) {
    const eventTimeMs = Date.parse(record.event_time);
    if (Number.isNaN(eventTimeMs)) {
      throw new InvalidModelError(`event_time is not a timestamp: ${record.event_time}`);
    }
    if (record.event_id === '') {
      throw new InvalidModelError('event_id must not be empty');
    }
    this.eventId = record.event_id;
    this.runId = record.run_id;
    this.strategyId = record.strategy_id;
    this.sequence = record.sequence;
    this.eventTime = record.event_time;
    this.eventTimeMs = eventTimeMs;
    this.type = record.type;
    this.text = record.content.text;
    this.details = record.details ?? {};
  }

  /** details.timeframe: the timeframe the event relates to, or null when the strategy did not name one. */
  get timeframe(): string | null {
    const value = this.details['timeframe'];
    return typeof value === 'string' && value !== '' ? value : null;
  }

  /** The text of the event followed by the timeframe it relates to (the label and tooltip of ws-protocol.md). */
  get labelledText(): string {
    const timeframe = this.timeframe;
    return timeframe === null ? this.text : `${this.text} (${timeframe})`;
  }

  /** details.marker_id of a MARKER event that acts on a marker (strategy.events.v1 rule 6), else null. */
  get markerId(): string | null {
    const value = this.details['marker_id'];
    return typeof value === 'string' && value !== '' ? value : null;
  }

  /** details.marker_action of a MARKER event; null when absent or not one of the known actions. */
  get markerAction(): MarkerActionName | null {
    const value = this.details['marker_action'];
    return MARKER_ACTIONS.find((action) => action === value) ?? null;
  }

  /**
   * This event drawn where `placing` stands: it keeps its own text, details and sequence but takes the
   * identity and the event_time of the event that created the marker (an update does not move it).
   * Presentation fields it does not carry are those the marker had.
   */
  placedAs(placing: StrategyEvent): StrategyEvent {
    return new StrategyEvent({
      event_id: placing.eventId,
      run_id: this.runId,
      strategy_id: this.strategyId,
      sequence: this.sequence,
      event_time: placing.eventTime,
      type: this.type,
      content: { text: this.text },
      details: MarkerPresentation.carried(placing.details, this.details),
    });
  }

  /** How a MARKER is drawn; meaningless for the other types, which ignore these fields. */
  get presentation(): MarkerPresentation {
    return new MarkerPresentation(this.details);
  }

  belongsToRun(runId: string): boolean {
    return this.runId === runId;
  }

  /** True when the strategy placed the event on this instrument (details.instrument). */
  concerns(instrument: string): boolean {
    return this.details['instrument'] === instrument;
  }
}
