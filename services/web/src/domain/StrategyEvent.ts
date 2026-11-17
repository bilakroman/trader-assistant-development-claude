import { InvalidModelError } from './errors';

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

const MARKER_TYPE = 'MARKER';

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

  isMarker(): boolean {
    return this.type === MARKER_TYPE;
  }

  belongsToRun(runId: string): boolean {
    return this.runId === runId;
  }

  /** True when the strategy placed the event on this instrument (details.instrument). */
  concerns(instrument: string): boolean {
    return this.details['instrument'] === instrument;
  }
}
