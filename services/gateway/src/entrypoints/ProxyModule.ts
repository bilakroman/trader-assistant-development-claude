import { Module } from '@nestjs/common';
import { GetCandles } from '../application/GetCandles';
import { OutcomesProxy } from '../application/OutcomesProxy';
import { RunsProxy } from '../application/RunsProxy';
import { Logger, UpstreamService } from '../application/ports';
import { AccessModule } from './AccessModule';
import { CandlesController } from './CandlesController';
import { OutcomesController } from './OutcomesController';
import { RunsController } from './RunsController';
import {
  GET_CANDLES,
  LOGGER,
  MARKET_DATA_SERVICE,
  OUTCOMES_PROXY,
  RUNS_PROXY,
  STRATEGY_MANAGEMENT_SERVICE,
  STRATEGY_OUTCOMES_SERVICE,
} from './tokens';

/** The REST proxies of market-data, strategy-management and strategy-outcomes. */
@Module({
  imports: [AccessModule],
  controllers: [CandlesController, RunsController, OutcomesController],
  providers: [
    {
      provide: GET_CANDLES,
      useFactory: (marketData: UpstreamService, logger: Logger): GetCandles =>
        new GetCandles(marketData, logger),
      inject: [MARKET_DATA_SERVICE, LOGGER],
    },
    {
      provide: RUNS_PROXY,
      useFactory: (management: UpstreamService, logger: Logger): RunsProxy =>
        new RunsProxy(management, logger),
      inject: [STRATEGY_MANAGEMENT_SERVICE, LOGGER],
    },
    {
      provide: OUTCOMES_PROXY,
      useFactory: (outcomes: UpstreamService, logger: Logger): OutcomesProxy =>
        new OutcomesProxy(outcomes, logger),
      inject: [STRATEGY_OUTCOMES_SERVICE, LOGGER],
    },
  ],
})
export class ProxyModule {}
