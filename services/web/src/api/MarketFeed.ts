import { Candle } from '../domain/Candle';
import { ChartState } from '../domain/ChartState';
import { ConnectionState } from '../domain/ConnectionState';
import { PageView } from '../domain/PageView';
import { ReconnectBackoff } from '../domain/ReconnectBackoff';
import { RunState } from '../domain/RunState';
import { SourceState } from '../domain/SourceState';
import { Timeframe } from '../domain/Timeframe';
import { BufferedStream } from './BufferedStream';
import { CandlesClient } from './CandlesClient';
import { UnauthorizedError } from './errors';
import { EventsClient } from './EventsClient';
import { ReplaySink } from './ReplayControl';
import { RunSink } from './RunControl';
import { RunsClient } from './RunsClient';
import { ScheduledCall, Scheduler } from './Scheduler';
import { ServerMessage, Subscription, SubscriptionKeys } from './ServerMessage';
import { SessionClient } from './SessionClient';
import { SourceClient } from './SourceClient';
import { SocketListener, WebSocketClient } from './WebSocketClient';

export interface FeedObserver {
  onView(view: PageView): void;
  onSessionEnded(): void;
}

export interface FeedClients {
  readonly candles: CandlesClient;
  readonly runs: RunsClient;
  readonly events: EventsClient;
  readonly session: SessionClient;
  readonly source: SourceClient;
}

/** The strategy of iteration 2 runs on M5 whatever the chart shows (D-047). */
export const STRATEGY_TIMEFRAME = Timeframe.M5;

/** GET /api/v1/source is read with every full load and then at this interval (ws-protocol.md). */
export const SOURCE_POLL_INTERVAL_MS = 10_000;

type Section = 'chart' | 'run' | 'markers';
type LiveMessage = Extract<ServerMessage, { kind: 'run' | 'strategy_event' }>;

/**
 * Implements the page loading order of ws-protocol.md: subscribe, buffer, load the REST data once
 * every subscription is confirmed, replace the state, apply the buffer, then apply live messages.
 * The chart, run and markers sections load, fail and retry independently (D-048).
 */
export class MarketFeed implements SocketListener, RunSink, ReplaySink {
  private readonly candleStream = new BufferedStream<Candle>((candle) => {
    if (this.state.applyLiveCandle(candle) === 'rewound') {
      this.restartAfterRewind();
      return;
    }
    this.publish();
  });
  private readonly liveStream = new BufferedStream<LiveMessage>((message) => {
    this.applyLive(message);
    this.publish();
  });
  private readonly keys = new SubscriptionKeys();
  private readonly unconfirmed = new Set<string>();
  private readonly retries = new Map<Section, ScheduledCall>();
  private readonly failures = new Map<Section, number>();
  private readonly generations = new Map<Section, number>();
  private sourceGeneration = 0;
  private sourceCheckRunning = false;
  private sourcePoll: ScheduledCall | null = null;
  private strategyTimeframe = STRATEGY_TIMEFRAME;
  private fullLoading = false;
  private connected = false;
  private observer: FeedObserver | null = null;

  constructor(
    private readonly state: ChartState,
    private readonly clients: FeedClients,
    private readonly socket: WebSocketClient,
    private readonly scheduler: Scheduler,
    private readonly retryBackoff: ReconnectBackoff,
  ) {}

  start(observer: FeedObserver): void {
    this.observer = observer;
    this.socket.connect(this);
  }

  stop(): void {
    this.observer = null;
    this.cancelRetries();
    this.invalidateLoads();
    this.sourcePoll?.cancel();
    this.sourcePoll = null;
    this.sourceGeneration += 1;
    this.sourceCheckRunning = false;
    this.socket.close();
  }

  /** What the page shows right now. */
  view(): PageView {
    return this.state.view();
  }

  /** How often refresh() must be called for the freshness indicator to keep up. */
  refreshIntervalMs(): number {
    return this.state.refreshIntervalMs();
  }

  /** Publishes the view again; the freshness indicator changes with time alone. */
  refresh(): void {
    if (this.state.needsSourceCheck() && !this.sourceCheckRunning) {
      this.loadSource();
    }
    this.publish();
  }

  /** Timeframe change: only the candle stream is touched (ws-protocol.md). */
  selectTimeframe(timeframe: Timeframe): void {
    const previous = this.state.chartTimeframe;
    if (previous.equals(timeframe)) {
      return;
    }
    this.cancelRetry('chart');
    this.bumpGeneration('chart');
    this.candleStream.hold();
    this.state.selectTimeframe(timeframe);
    if (this.socketIsOpen()) {
      const old = this.candlesSubscription(previous);
      this.unconfirmed.delete(this.keys.of(old));
      this.socket.unsubscribe(old);
      this.subscribeTo(this.candlesSubscription(timeframe));
    }
    this.publish();
  }

  onOpen(): void {
    this.beginFullLoad();
  }

  onConnectionChange(connection: ConnectionState): void {
    this.connected = connection.isConnected();
    this.state.setConnection(connection);
    this.publish();
  }

  onAttemptFailed(): void {
    // A refused handshake looks like any failed attempt to the browser; the session tells them apart.
    void this.clients.session.current().catch((error: unknown) => {
      if (error instanceof UnauthorizedError) {
        this.endSession();
      }
    });
  }

  onSessionEnded(): void {
    this.endSession();
  }

  onInvalidFrame(): void {
    // A malformed frame carries nothing to draw; the connection stays open (ws-protocol.md).
  }

  onMessage(message: ServerMessage): void {
    switch (message.kind) {
      case 'subscribed':
        this.confirm(this.keys.of(message.subscription));
        return;
      case 'candle':
        this.candleStream.receive(message.candle);
        return;
      case 'strategy_event':
      case 'run':
        this.liveStream.receive(message);
        return;
      default:
        return;
    }
  }

  applyRun(run: RunState): void {
    if (this.state.applyRun(run)) {
      this.followStrategyTimeframe(run);
    }
    this.publish();
  }

  /** The answer of an own pause or resume request; a poll sent before it is no longer applied. */
  applySource(source: SourceState): void {
    this.sourceGeneration += 1;
    this.sourceCheckRunning = false;
    this.state.applySource(source);
    this.publish();
  }

  reloadLatestRun(): void {
    this.cancelRetry('run');
    this.loadRun();
  }

  endSession(): void {
    const observer = this.observer;
    this.stop();
    observer?.onSessionEnded();
  }

  private beginFullLoad(): void {
    this.cancelRetries();
    this.invalidateLoads();
    this.candleStream.hold();
    this.liveStream.hold();
    this.state.resetAll();
    this.fullLoading = true;
    this.unconfirmed.clear();
    this.subscribeTo(this.candlesSubscription(this.state.chartTimeframe));
    this.subscribeTo({
      channel: 'strategy_events',
      instrument: this.state.chartInstrument,
      timeframe: this.strategyTimeframe.name,
    });
    this.subscribeTo({ channel: 'runs' });
    this.publish();
  }

  private confirm(key: string): void {
    this.unconfirmed.delete(key);
    if (this.fullLoading) {
      if (this.unconfirmed.size === 0) {
        this.fullLoading = false;
        this.loadChart();
        this.loadRun();
        this.loadSource();
        this.keepPollingSource();
      }
      return;
    }
    if (key === this.keys.of(this.candlesSubscription(this.state.chartTimeframe))) {
      this.loadChart();
    }
  }

  /** The replay started again: everything is dropped and loaded anew, as after a reconnection. */
  private restartAfterRewind(): void {
    const chart = this.candlesSubscription(this.state.chartTimeframe);
    const events = this.strategyEventsSubscription(this.strategyTimeframe);
    for (const subscription of [chart, events, { channel: 'runs' } as const]) {
      this.socket.unsubscribe(subscription);
    }
    this.beginFullLoad();
  }

  /** A failure leaves the last known source in place; the next poll tries again. */
  private loadSource(): void {
    const generation = ++this.sourceGeneration;
    this.sourceCheckRunning = true;
    this.clients.source
      .current()
      .then((source) => {
        if (this.observer === null || generation !== this.sourceGeneration) {
          return;
        }
        this.sourceCheckRunning = false;
        this.state.applySource(source);
        this.publish();
      })
      .catch((error: unknown) => {
        if (this.observer === null || generation !== this.sourceGeneration) {
          return;
        }
        this.sourceCheckRunning = false;
        if (error instanceof UnauthorizedError) {
          this.endSession();
        }
      });
  }

  private keepPollingSource(): void {
    if (this.sourcePoll !== null) {
      return;
    }
    const poll = (): void => {
      this.loadSource();
      this.sourcePoll = this.scheduler.schedule(poll, SOURCE_POLL_INTERVAL_MS);
    };
    this.sourcePoll = this.scheduler.schedule(poll, SOURCE_POLL_INTERVAL_MS);
  }

  private loadChart(): void {
    const generation = this.bumpGeneration('chart');
    this.state.startLoading('chart');
    this.publish();
    this.clients.candles
      .fetch(this.state.chartInstrument, this.state.chartTimeframe.name)
      .then((history) => {
        if (this.isStale('chart', generation)) {
          return;
        }
        this.state.applyHistory(history);
        this.succeed('chart');
        this.candleStream.release();
      })
      .catch((error: unknown) => {
        this.fail('chart', generation, error, () => {
          this.loadChart();
        });
      });
  }

  private loadRun(): void {
    const generation = this.bumpGeneration('run');
    this.state.startLoading('run');
    this.publish();
    this.clients.runs
      .latest()
      .then((run) => {
        if (this.isStale('run', generation)) {
          return;
        }
        if (run !== null) {
          this.applyRun(run);
        }
        this.succeed('run');
        this.loadEvents();
      })
      .catch((error: unknown) => {
        const retrying = this.fail('run', generation, error, () => {
          this.loadRun();
        });
        if (retrying) {
          this.liveStream.release();
        }
      });
  }

  private loadEvents(): void {
    const run = this.state.latestRun();
    if (run === null || run.instrument !== this.state.chartInstrument) {
      this.succeed('markers');
      this.liveStream.release();
      return;
    }
    const generation = this.bumpGeneration('markers');
    this.state.startLoading('markers');
    this.publish();
    this.clients.events
      .listAll(run.runId)
      .then((events) => {
        if (this.isStale('markers', generation)) {
          return;
        }
        this.state.applyEvents(events);
        this.succeed('markers');
        this.liveStream.release();
      })
      .catch((error: unknown) => {
        const retrying = this.fail('markers', generation, error, () => {
          this.loadEvents();
        });
        if (retrying) {
          this.liveStream.release();
        }
      });
  }

  private applyLive(message: LiveMessage): void {
    if (message.kind === 'run') {
      if (this.state.applyRun(message.run)) {
        this.followStrategyTimeframe(message.run);
      }
    } else {
      this.state.applyEvent(message.event);
    }
  }

  /** The strategy_events subscription follows the timeframe of the latest run (ws-protocol.md). */
  private followStrategyTimeframe(run: RunState): void {
    if (run.timeframe.equals(this.strategyTimeframe) || !this.socketIsOpen()) {
      return;
    }
    const previous = this.strategyEventsSubscription(this.strategyTimeframe);
    this.strategyTimeframe = run.timeframe;
    this.socket.unsubscribe(previous);
    this.subscribeTo(this.strategyEventsSubscription(run.timeframe));
  }

  private succeed(section: Section): void {
    this.failures.delete(section);
    this.state.setSection(section, 'ok');
    this.publish();
  }

  /** Marks the section as failed and retries it with the reconnection backoff; false when moot. */
  private fail(section: Section, generation: number, error: unknown, retry: () => void): boolean {
    if (this.isStale(section, generation)) {
      return false;
    }
    if (error instanceof UnauthorizedError) {
      this.endSession();
      return false;
    }
    const failed = this.failures.get(section) ?? 0;
    this.failures.set(section, failed + 1);
    this.state.setSection(section, 'error');
    this.publish();
    this.retries.set(
      section,
      this.scheduler.schedule(() => {
        this.retries.delete(section);
        retry();
      }, this.retryBackoff.delayMs(failed)),
    );
    return true;
  }

  private subscribeTo(subscription: Subscription): void {
    this.unconfirmed.add(this.keys.of(subscription));
    this.socket.subscribe(subscription);
  }

  private candlesSubscription(timeframe: Timeframe): Subscription {
    return {
      channel: 'candles',
      instrument: this.state.chartInstrument,
      timeframe: timeframe.name,
    };
  }

  private strategyEventsSubscription(timeframe: Timeframe): Subscription {
    return {
      channel: 'strategy_events',
      instrument: this.state.chartInstrument,
      timeframe: timeframe.name,
    };
  }

  private socketIsOpen(): boolean {
    return this.connected;
  }

  private bumpGeneration(section: Section): number {
    const next = (this.generations.get(section) ?? 0) + 1;
    this.generations.set(section, next);
    return next;
  }

  private isStale(section: Section, generation: number): boolean {
    return this.observer === null || this.generations.get(section) !== generation;
  }

  private invalidateLoads(): void {
    for (const section of ['chart', 'run', 'markers'] as const) {
      this.bumpGeneration(section);
    }
  }

  private cancelRetry(section: Section): void {
    this.retries.get(section)?.cancel();
    this.retries.delete(section);
  }

  private cancelRetries(): void {
    for (const section of [...this.retries.keys()]) {
      this.cancelRetry(section);
    }
    this.failures.clear();
  }

  private publish(): void {
    this.observer?.onView(this.state.view());
  }
}
