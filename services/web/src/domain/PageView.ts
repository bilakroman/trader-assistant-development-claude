import { ConnectionState } from './ConnectionState';
import { FreshnessReading } from './DataFreshness';
import { MarketSnapshot } from './MarketSnapshot';
import { RunState } from './RunState';
import { SourceState } from './SourceState';
import { Timeframe } from './Timeframe';

export type SectionStatus = 'loading' | 'ok' | 'error';

/** Status of the three independent screen sections (D-048). */
export interface SectionStatuses {
  readonly chart: SectionStatus;
  readonly run: SectionStatus;
  readonly markers: SectionStatus;
}

/** Everything the page shows, at one instant. */
export class PageView {
  constructor(
    readonly timeframe: Timeframe,
    readonly connection: ConnectionState,
    readonly snapshot: MarketSnapshot,
    readonly run: RunState | null,
    readonly sections: SectionStatuses,
    readonly freshness: FreshnessReading,
    readonly source: SourceState | null,
  ) {}

  /** The chart section's error state is the data-unavailable state of ws-protocol.md. */
  isDataUnavailable(): boolean {
    return this.sections.chart === 'error';
  }

  /** Start needs a known run state without an active run. */
  canStart(): boolean {
    return this.sections.run === 'ok' && !(this.run?.isActive() ?? false);
  }

  canStop(): boolean {
    return this.sections.run === 'ok' && (this.run?.isActive() ?? false);
  }

  /** The pause control belongs to the replay alone: the run does not matter. */
  canControlReplay(): boolean {
    return this.source?.isPausable() ?? false;
  }

  isReplayPaused(): boolean {
    return this.source?.isPaused() ?? false;
  }
}
