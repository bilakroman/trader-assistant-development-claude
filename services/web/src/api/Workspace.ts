import { Clock, RandomSource } from '../domain/Clock';
import { ChartState } from '../domain/ChartState';
import { DataFreshness } from '../domain/DataFreshness';
import { MarkerLayout } from '../domain/MarkerLayout';
import { MarkerVisibility } from '../domain/MarkerVisibility';
import { ReconnectBackoff } from '../domain/ReconnectBackoff';
import { Timeframe } from '../domain/Timeframe';
import { CandlesClient } from './CandlesClient';
import { EventsClient } from './EventsClient';
import { Fetcher } from './Fetcher';
import { GatewayHttp } from './GatewayHttp';
import { MarketFeed } from './MarketFeed';
import { ReplayControl } from './ReplayControl';
import { RunControl } from './RunControl';
import { RunsClient } from './RunsClient';
import { Scheduler } from './Scheduler';
import { ServerMessageParser } from './ServerMessage';
import { SessionClient } from './SessionClient';
import { SourceClient } from './SourceClient';
import { SocketFactory } from './SocketPort';
import { WebSocketClient } from './WebSocketClient';

/** What a logged-in page works with. */
export interface Workspace {
  readonly feed: MarketFeed;
  readonly runControl: RunControl;
  readonly replayControl: ReplayControl;
}

export interface WorkspaceFactory {
  create(timeframe: Timeframe): Workspace;
}

export interface WorkspaceSettings {
  readonly instrument: string;
  readonly socketUrl: string;
  /** Interval of the chart stream's updates; freshness is judged against it (D-048). */
  readonly updateIntervalMs: number;
  /** Least silence that counts as delayed, whatever the update interval (design-i3.md). */
  readonly freshnessFloorMs: number;
}

export interface WorkspaceTransports {
  readonly fetcher: Fetcher;
  readonly sockets: SocketFactory;
  readonly scheduler: Scheduler;
  readonly clock: Clock;
  readonly random: RandomSource;
}

/** Wires one feed, its clients and the run and replay controls together for a login. */
export class DefaultWorkspaceFactory implements WorkspaceFactory {
  constructor(
    private readonly settings: WorkspaceSettings,
    private readonly transports: WorkspaceTransports,
    private readonly session: SessionClient,
  ) {}

  create(timeframe: Timeframe): Workspace {
    const { fetcher, sockets, scheduler, clock, random } = this.transports;
    const http = new GatewayHttp(fetcher);
    const backoff = new ReconnectBackoff(random);
    const runs = new RunsClient(http);
    const source = new SourceClient(http);
    const feed = new MarketFeed(
      new ChartState(
        this.settings.instrument,
        timeframe,
        new MarkerLayout(),
        new MarkerVisibility(),
        new DataFreshness(this.settings.updateIntervalMs, this.settings.freshnessFloorMs, clock),
      ),
      {
        candles: new CandlesClient(http),
        runs,
        events: new EventsClient(http),
        session: this.session,
        source,
      },
      new WebSocketClient(
        sockets,
        this.settings.socketUrl,
        new ServerMessageParser(),
        backoff,
        scheduler,
      ),
      scheduler,
      backoff,
    );
    return {
      feed,
      runControl: new RunControl(runs, feed, this.settings.instrument),
      replayControl: new ReplayControl(source, feed),
    };
  }
}
