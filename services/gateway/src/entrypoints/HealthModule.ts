import { Module } from '@nestjs/common';
import { Readiness } from '../application/Readiness';
import { CandleFeed, RunFeed, SessionStore, StrategyEventFeed } from '../application/ports';
import { HealthController } from './HealthController';
import { RealtimeModule } from './RealtimeModule';
import { SessionModule } from './SessionModule';
import { CANDLE_FEED, EVENT_FEED, READINESS, RUN_FEED, SESSION_STORE } from './tokens';

@Module({
  imports: [RealtimeModule, SessionModule],
  controllers: [HealthController],
  providers: [
    {
      provide: READINESS,
      useFactory: (
        candles: CandleFeed,
        events: StrategyEventFeed,
        runs: RunFeed,
        sessions: SessionStore,
      ): Readiness => new Readiness(candles, events, runs, sessions),
      inject: [CANDLE_FEED, EVENT_FEED, RUN_FEED, SESSION_STORE],
    },
  ],
})
export class HealthModule {}
