import { CandleHistoryClient, CandleFeed, StrategyEventFeed } from './ports';

export interface ReadinessReport {
  readonly ready: boolean;
  readonly checks: Readonly<Record<string, 'ok' | 'unavailable'>>;
}

/** Ready when both Kafka consumers are connected and market-data is reachable. */
export class Readiness {
  constructor(
    private readonly candleFeed: CandleFeed,
    private readonly eventFeed: StrategyEventFeed,
    private readonly history: CandleHistoryClient,
  ) {}

  async report(): Promise<ReadinessReport> {
    const consumersConnected = this.candleFeed.isConnected() && this.eventFeed.isConnected();
    const marketDataReachable = await this.history.isReachable();
    return {
      ready: consumersConnected && marketDataReachable,
      checks: {
        kafka_consumers: consumersConnected ? 'ok' : 'unavailable',
        market_data: marketDataReachable ? 'ok' : 'unavailable',
      },
    };
  }
}
