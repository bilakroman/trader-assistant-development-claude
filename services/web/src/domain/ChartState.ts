import { Candle } from './Candle';
import { CandleSeries } from './CandleSeries';
import { ConnectionState } from './ConnectionState';
import { DataFreshness } from './DataFreshness';
import { EventLog } from './EventLog';
import { MarkerLayout } from './MarkerLayout';
import { MarketSnapshot } from './MarketSnapshot';
import { PageView, SectionStatus } from './PageView';
import { RunState } from './RunState';
import { RunTracker } from './RunTracker';
import { StrategyEvent } from './StrategyEvent';
import { Timeframe } from './Timeframe';

/**
 * The page's data and the rules that combine it: candles of the chart's timeframe, the events held,
 * the latest run and which markers are drawn (the latest run's, on the chart's candles).
 */
export class ChartState {
  private readonly series: CandleSeries;
  private readonly log = new EventLog();
  private readonly runs = new RunTracker();
  private connection = ConnectionState.idle();
  private chart: SectionStatus = 'loading';
  private run: SectionStatus = 'loading';
  private markers: SectionStatus = 'loading';

  constructor(
    private readonly instrument: string,
    private timeframe: Timeframe,
    private readonly layout: MarkerLayout,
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

  /** A live candle message of the chart's stream. */
  applyLiveCandle(candle: Candle): void {
    if (this.series.apply(candle)) {
      this.freshness.recordUpdate();
    }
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
    return new PageView(
      this.timeframe,
      this.connection,
      this.snapshot(),
      this.runs.current(),
      { chart: this.chart, run: this.run, markers: this.markers },
      this.freshness.reading(),
    );
  }

  private snapshot(): MarketSnapshot {
    const latest = this.runs.current();
    const markers =
      latest === null
        ? []
        : this.layout.place(
            this.log.markersOf(latest.runId, this.instrument),
            this.series,
            this.timeframe,
          );
    return new MarketSnapshot(this.series.candles(), markers);
  }

  private dropEventsOfOtherRuns(): void {
    const latest = this.runs.current();
    if (latest !== null) {
      this.log.retainRun(latest.runId);
    }
  }
}
