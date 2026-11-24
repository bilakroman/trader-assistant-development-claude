import { GatewayHttp } from '../../src/api/GatewayHttp';
import { FeedObserver } from '../../src/api/MarketFeed';
import { SessionClient } from '../../src/api/SessionClient';
import { DefaultWorkspaceFactory, Workspace } from '../../src/api/Workspace';
import { PageView } from '../../src/domain/PageView';
import { Timeframe } from '../../src/domain/Timeframe';
import { FakeClock, FixedRandom, flushPromises, ManualScheduler } from './Doubles';
import { FakeSocketFactory } from './FakeSocketFactory';
import { MockGateway } from './MockGateway';

export const UPDATE_INTERVAL_MS = 500;
export const FRESHNESS_FLOOR_MS = 0;

/** A gateway (REST mock plus fake socket) with a workspace wired to it. */
export class PageHarness implements FeedObserver {
  readonly gateway = new MockGateway();
  readonly sockets = new FakeSocketFactory();
  readonly scheduler = new ManualScheduler();
  readonly clock = new FakeClock();
  readonly session = new SessionClient(new GatewayHttp(this.gateway));
  readonly views: PageView[] = [];
  sessionEnded = 0;
  private readonly factory = new DefaultWorkspaceFactory(
    {
      instrument: 'EURUSD',
      socketUrl: 'ws://page/ws',
      updateIntervalMs: UPDATE_INTERVAL_MS,
      freshnessFloorMs: FRESHNESS_FLOOR_MS,
    },
    {
      fetcher: this.gateway,
      sockets: this.sockets,
      scheduler: this.scheduler,
      clock: this.clock,
      random: new FixedRandom(0),
    },
    this.session,
  );

  workspace(timeframe: Timeframe = Timeframe.M1): Workspace {
    return this.factory.create(timeframe);
  }

  onView(view: PageView): void {
    this.views.push(view);
  }

  onSessionEnded(): void {
    this.sessionEnded += 1;
  }

  get view(): PageView {
    const view = this.views.at(-1);
    if (view === undefined) {
      throw new Error('no view was published');
    }
    return view;
  }

  /** The socket opens and the gateway answers every subscription; REST answers follow. */
  async connect(): Promise<void> {
    this.sockets.serverOpens();
    this.sockets.serverConfirmsSubscriptions();
    await flushPromises();
  }

  async settle(): Promise<void> {
    await flushPromises();
  }
}
