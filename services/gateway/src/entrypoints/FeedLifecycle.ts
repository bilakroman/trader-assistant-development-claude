import { Inject, Injectable, OnApplicationBootstrap, OnModuleDestroy } from '@nestjs/common';
import { RealtimeService } from '../application/RealtimeService';
import { CandleFeed, Logger, RunFeed, StrategyEventFeed } from '../application/ports';
import { CANDLE_FEED, EVENT_FEED, LOGGER, REALTIME_SERVICE, RUN_FEED } from './tokens';

const EXIT_CODE_FEED_FAILED = 1;

/** Starts the Kafka consumers with the process and stops them before it ends. */
@Injectable()
export class FeedLifecycle implements OnApplicationBootstrap, OnModuleDestroy {
  constructor(
    @Inject(CANDLE_FEED) private readonly candleFeed: CandleFeed,
    @Inject(EVENT_FEED) private readonly eventFeed: StrategyEventFeed,
    @Inject(RUN_FEED) private readonly runFeed: RunFeed,
    @Inject(REALTIME_SERVICE) private readonly realtime: RealtimeService,
    @Inject(LOGGER) private readonly logger: Logger,
  ) {}

  /** Runs in the background so that the HTTP port opens at once; a failed start ends the process for a restart. */
  onApplicationBootstrap(): void {
    const listener = this.realtime.publish.bind(this.realtime);
    void Promise.all([
      this.candleFeed.start(listener),
      this.eventFeed.start(listener),
      this.runFeed.start(listener),
    ]).catch((error: unknown) => {
      this.logger.error('kafka consumers failed to start', {
        reason: error instanceof Error ? error.message : 'unknown error',
      });
      process.exit(EXIT_CODE_FEED_FAILED);
    });
  }

  async onModuleDestroy(): Promise<void> {
    this.realtime.closeAll();
    await Promise.all([this.candleFeed.stop(), this.eventFeed.stop(), this.runFeed.stop()]);
  }
}
