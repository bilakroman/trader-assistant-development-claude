import { CandleFeed, RunFeed, SessionStore, StrategyEventFeed } from './ports';

export interface ReadinessReport {
  readonly ready: boolean;
  readonly checks: Readonly<Record<string, 'ok' | 'unavailable'>>;
}

/** Ready when the Kafka consumers are connected and Redis is reachable; upstream services are not part of it. */
export class Readiness {
  constructor(
    private readonly candleFeed: CandleFeed,
    private readonly eventFeed: StrategyEventFeed,
    private readonly runFeed: RunFeed,
    private readonly sessions: SessionStore,
  ) {}

  async report(): Promise<ReadinessReport> {
    const consumersConnected =
      this.candleFeed.isConnected() && this.eventFeed.isConnected() && this.runFeed.isConnected();
    const redisReachable = await this.sessions.isReachable();
    return {
      ready: consumersConnected && redisReachable,
      checks: {
        kafka_consumers: consumersConnected ? 'ok' : 'unavailable',
        redis: redisReachable ? 'ok' : 'unavailable',
      },
    };
  }
}
