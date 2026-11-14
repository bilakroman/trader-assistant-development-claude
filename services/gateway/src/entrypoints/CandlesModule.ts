import { Module } from '@nestjs/common';
import { GetCandles } from '../application/GetCandles';
import { CandleHistoryClient, Logger } from '../application/ports';
import { AccessModule } from './AccessModule';
import { CandlesController } from './CandlesController';
import { CANDLE_HISTORY_CLIENT, GET_CANDLES, LOGGER } from './tokens';

@Module({
  imports: [AccessModule],
  controllers: [CandlesController],
  providers: [
    {
      provide: GET_CANDLES,
      useFactory: (history: CandleHistoryClient, logger: Logger): GetCandles =>
        new GetCandles(history, logger),
      inject: [CANDLE_HISTORY_CLIENT, LOGGER],
    },
  ],
})
export class CandlesModule {}
