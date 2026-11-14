import { Module } from '@nestjs/common';
import { Readiness } from '../application/Readiness';
import { CandleFeed, CandleHistoryClient, StrategyEventFeed } from '../application/ports';
import { HealthController } from './HealthController';
import { RealtimeModule } from './RealtimeModule';
import { CANDLE_FEED, CANDLE_HISTORY_CLIENT, EVENT_FEED, READINESS } from './tokens';

@Module({
  imports: [RealtimeModule],
  controllers: [HealthController],
  providers: [
    {
      provide: READINESS,
      useFactory: (
        candles: CandleFeed,
        events: StrategyEventFeed,
        history: CandleHistoryClient,
      ): Readiness => new Readiness(candles, events, history),
      inject: [CANDLE_FEED, EVENT_FEED, CANDLE_HISTORY_CLIENT],
    },
  ],
})
export class HealthModule {}
