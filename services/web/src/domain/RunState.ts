import { InvalidModelError } from './errors';
import { Timeframe } from './Timeframe';

export interface RunRecord {
  readonly run_id: string;
  readonly strategy_id: string;
  readonly instrument: string;
  readonly timeframe: string;
  readonly mode: string;
  readonly state: string;
  readonly state_reason?: string;
  readonly state_version: number;
  readonly created_at: string;
  readonly started_at?: string;
  readonly stopped_at?: string;
  readonly updated_at: string;
}

const ACTIVE_STATES: readonly string[] = ['starting', 'running', 'stopping'];
const KNOWN_STATES: readonly string[] = [
  'created',
  'starting',
  'running',
  'waiting_for_data',
  'stopping',
  'stopped',
  'completed',
  'failed',
  'unknown',
];

/** Immutable state of one run. Of two representations of a run the higher state_version wins. */
export class RunState {
  readonly runId: string;
  readonly instrument: string;
  readonly timeframe: Timeframe;
  readonly state: string;
  readonly reason: string | null;
  readonly stateVersion: number;
  readonly createdAtMs: number;

  constructor(record: RunRecord) {
    const createdAtMs = Date.parse(record.created_at);
    if (Number.isNaN(createdAtMs)) {
      throw new InvalidModelError(`run created_at is not a timestamp: ${record.created_at}`);
    }
    if (!Number.isInteger(record.state_version) || record.state_version < 1) {
      throw new InvalidModelError(
        `run state_version must be an integer >= 1: ${String(record.state_version)}`,
      );
    }
    if (!KNOWN_STATES.includes(record.state)) {
      throw new InvalidModelError(`run state is unknown: ${record.state}`);
    }
    this.runId = record.run_id;
    this.instrument = record.instrument;
    this.timeframe = Timeframe.parse(record.timeframe);
    this.state = record.state;
    this.reason = record.state_reason ?? null;
    this.stateVersion = record.state_version;
    this.createdAtMs = createdAtMs;
  }

  /** Starting, running and stopping runs; at most one run is active. */
  isActive(): boolean {
    return ACTIVE_STATES.includes(this.state);
  }

  isSameRun(other: RunState): boolean {
    return this.runId === other.runId;
  }

  /** True when this representation of the same run replaces `other`. */
  supersedes(other: RunState): boolean {
    return this.isSameRun(other) && this.stateVersion > other.stateVersion;
  }

  /** True when this run was created after `other`, which makes it the latest run. */
  isNewerRunThan(other: RunState): boolean {
    return !this.isSameRun(other) && this.createdAtMs > other.createdAtMs;
  }
}
