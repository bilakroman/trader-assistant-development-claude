import { Candle } from './Candle';
import { CandleSeries } from './CandleSeries';
import { ConnectionState } from './ConnectionState';
import { DataFreshness } from './DataFreshness';
import { EventLog } from './EventLog';
import { MarkerActions } from './MarkerActions';
import { MarkerLayout } from './MarkerLayout';
import { MarkerVisibility } from './MarkerVisibility';
import { MarketSnapshot } from './MarketSnapshot';
import { PageView, SectionStatus } from './PageView';
import { RunState } from './RunState';
import { RunTracker } from './RunTracker';
import { SourceState } from './SourceState';
import { StrategyEvent } from './StrategyEvent';
import { Timeframe } from './Timeframe';

export type LiveCandleOutcome = 'applied' | 'ignored' | 'rewound';

/**
 * The page's data and the rules that combine it: candles of the chart's timeframe, the events held,
 * the latest run and which markers are drawn (the latest run's, on the chart's candles).
 */
export class ChartState {
  private readonly series: CandleSeries;
  private readonly log = new EventLog();
  private readonly actions = new MarkerActions();
  private readonly runs = new RunTracker();
  private source: SourceState | null = null;
  private connection = ConnectionState.idle();
  private chart: SectionStatus = 'loading';
  private run: SectionStatus = 'loading';
  private markers: SectionStatus = 'loading';

  constructor(
    private readonly instrument: string,
    private timeframe: Timeframe,
    private readonly layout: MarkerLayout,
    private readonly visibility: MarkerVisibility,
    private readonly freshness: DataFreshness,
  ) {
    this.series = new CandleSeries(instrument, timeframe.name);
  }

  get chartTimeframe(): Timeframe {
    return this.timeframe;
  }

  get chartInstrument(): string {
    return this.instrument;
  }

  latestRun(): RunState | null {
    return this.runs.current();
  }

  /** Starts a full load: everything is dropped except the chart's instrument and timeframe. */
  resetAll(): void {
    this.series.reset();
    this.log.reset();
    this.runs.reset();
    this.freshness.restart();
    this.chart = 'loading';
    this.run = 'loading';
    this.markers = 'loading';
  }

  /** Switches the chart's timeframe; only the candles are dropped, the events stay and are re-placed. */
  selectTimeframe(timeframe: Timeframe): void {
    this.timeframe = timeframe;
    this.series.reset(timeframe.name);
    this.freshness.restart();
    this.chart = 'loading';
  }

  /**
   * A live candle message of the chart's stream. A candle that opens before the latest drawn one
   * means the replay started again; nothing is applied then and the caller loads everything anew.
   */
  applyLiveCandle(candle: Candle): LiveCandleOutcome {
    if (this.series.isRewoundBy(candle)) {
      return 'rewound';
    }
    if (!this.series.apply(candle)) {
      return 'ignored';
    }
    this.freshness.recordUpdate();
    return 'applied';
  }

  /** The answer of GET /api/v1/source. */
  applySource(source: SourceState): void {
    this.source = source;
    this.freshness.observeSource(source);
  }

  /** True when a silent replay should be checked for its end before it is reported delayed. */
  needsSourceCheck(): boolean {
    return this.freshness.needsSourceCheck();
  }

  /** How often the view must be refreshed for the freshness indicator to keep up. */
  refreshIntervalMs(): number {
    return this.freshness.refreshIntervalMs();
  }

  /** The REST history: the series was emptied when the load began, so this is the replacement. */
  applyHistory(history: readonly Candle[]): void {
    this.series.applyAll(history);
    this.freshness.restart();
  }

  applyEvent(event: StrategyEvent): void {
    this.log.add(event);
  }

  applyEvents(events: readonly StrategyEvent[]): void {
    for (const event of events) {
      this.log.add(event);
    }
  }

  /** Applies a run representation, returns true when the latest run changed; a new latest run removes the previous run's markers. */
  applyRun(run: RunState): boolean {
    if (!this.runs.apply(run)) {
      return false;
    }
    this.dropEventsOfOtherRuns();
    return true;
  }

  setConnection(connection: ConnectionState): void {
    this.connection = connection;
  }

  /** A request starts; a section that failed keeps showing its error until a request succeeds. */
  startLoading(section: 'chart' | 'run' | 'markers'): void {
    if (this[section] !== 'error') {
      this[section] = 'loading';
    }
  }

  setSection(section: 'chart' | 'run' | 'markers', status: SectionStatus): void {
    this[section] = status;
  }

  view(): PageView {
    const snapshot = this.snapshot();
    return new PageView(
      this.timeframe,
      this.connection,
      snapshot,
      this.runs.current(),
      { chart: this.chart, run: this.run, markers: this.markers },
      this.freshness.reading(),
      this.source ?? this.sourceOfCandles(snapshot),
    );
  }

  private snapshot(): MarketSnapshot {
    const latest = this.runs.current();
    const markers =
      latest === null
        ? []
        : this.layout.place(
            this.visibility.filter(
              this.actions.visible(this.log.drawnOf(latest.runId, this.instrument)),
              this.timeframe,
            ),
            this.series,
            this.timeframe,
          );
    return new MarketSnapshot(this.series.candles(), markers);
  }

  /** Before the first answer of the source endpoint the label follows the drawn candles. */
  private sourceOfCandles(snapshot: MarketSnapshot): SourceState | null {
    const last = snapshot.candles.at(-1);
    return last === undefined ? null : SourceState.inferred(last.source, this.instrument);
  }

  private dropEventsOfOtherRuns(): void {
    const latest = this.runs.current();
    if (latest !== null) {
      this.log.retainRun(latest.runId);
    }
  }
}
