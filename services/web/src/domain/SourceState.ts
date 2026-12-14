import { DataSource } from './Candle';
import { InvalidModelError } from './errors';

export interface SourceRecord {
  readonly mode: string;
  readonly source: string;
  readonly instrument: string;
  readonly state: string;
  readonly cursor_time?: string;
  readonly data_first_time?: string;
  readonly data_last_time?: string;
}

const REPLAY_MODE = 'replay';
const PAUSED_STATE = 'paused';
const FINISHED_STATE = 'finished';
const KNOWN_MODES: readonly string[] = ['generator', REPLAY_MODE];
const KNOWN_STATES: readonly string[] = ['running', PAUSED_STATE, FINISHED_STATE];
const KNOWN_SOURCES: readonly string[] = ['synthetic', 'provider', 'histdata'];
const SOURCE_TEXTS: Readonly<Record<DataSource, string>> = {
  synthetic: 'Synthetic data',
  provider: 'Provider data',
  histdata: 'Historical data (histdata)',
};

/** Immutable answer of GET /api/v1/source (market-source.schema.json): which source feeds the chart. */
export class SourceState {
  private constructor(
    readonly source: DataSource,
    readonly instrument: string,
    private readonly replay: boolean,
    private readonly state: string,
    readonly cursorTime: string | null,
  ) {}

  /** Fails fast on a value the contract does not define. */
  static fromRecord(record: SourceRecord): SourceState {
    if (!KNOWN_MODES.includes(record.mode)) {
      throw new InvalidModelError(`source mode is unknown: ${record.mode}`);
    }
    if (!KNOWN_STATES.includes(record.state)) {
      throw new InvalidModelError(`source state is unknown: ${record.state}`);
    }
    if (!KNOWN_SOURCES.includes(record.source)) {
      throw new InvalidModelError(`source is unknown: ${record.source}`);
    }
    const cursorTime = record.cursor_time ?? null;
    if (cursorTime !== null && Number.isNaN(Date.parse(cursorTime))) {
      throw new InvalidModelError(`source cursor_time is not a timestamp: ${cursorTime}`);
    }
    return new SourceState(
      record.source as DataSource,
      record.instrument,
      record.mode === REPLAY_MODE,
      record.state,
      cursorTime,
    );
  }

  /** What the page knows before the first answer: the source of the candles it draws. */
  static inferred(source: DataSource, instrument: string): SourceState {
    return new SourceState(source, instrument, false, 'running', null);
  }

  isReplay(): boolean {
    return this.replay;
  }

  isPaused(): boolean {
    return this.state === PAUSED_STATE;
  }

  isFinished(): boolean {
    return this.state === FINISHED_STATE;
  }

  /** Only a replay that has not reached its end can be paused or resumed. */
  isPausable(): boolean {
    return this.replay && !this.isFinished();
  }

  isSynthetic(): boolean {
    return this.source === 'synthetic';
  }

  /** Text of the source label, without the instrument. */
  get text(): string {
    return SOURCE_TEXTS[this.source];
  }

  /** Replay position as UTC text, for example "2025-01-02 08:01 UTC"; empty before the first candle. */
  cursorText(): string {
    if (this.cursorTime === null) {
      return '';
    }
    return `${new Date(this.cursorTime).toISOString().slice(0, 16).replace('T', ' ')} UTC`;
  }
}
