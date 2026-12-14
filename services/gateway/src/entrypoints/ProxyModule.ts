import { Module } from '@nestjs/common';
import { GetCandles } from '../application/GetCandles';
import { GetMarketSource } from '../application/GetMarketSource';
import { OutcomesProxy } from '../application/OutcomesProxy';
import { ReplayProxy } from '../application/ReplayProxy';
import { RunsProxy } from '../application/RunsProxy';
import { Logger, UpstreamService } from '../application/ports';
import { AccessModule } from './AccessModule';
import { CandlesController } from './CandlesController';
import { OutcomesController } from './OutcomesController';
import { RunsController } from './RunsController';
import { SourceController } from './SourceController';
import {
  GET_CANDLES,
  GET_MARKET_SOURCE,
  LOGGER,
  MARKET_DATA_SERVICE,
  OUTCOMES_PROXY,
  REPLAY_PROXY,
  RUNS_PROXY,
  STRATEGY_MANAGEMENT_SERVICE,
  STRATEGY_OUTCOMES_SERVICE,
} from './tokens';

/** The REST proxies of market-data, strategy-management and strategy-outcomes. */
@Module({
  imports: [AccessModule],
  controllers: [CandlesController, RunsController, OutcomesController, SourceController],
  providers: [
    {
      provide: GET_MARKET_SOURCE,
      useFactory: (marketData: UpstreamService, logger: Logger): GetMarketSource =>
        new GetMarketSource(marketData, logger),
      inject: [MARKET_DATA_SERVICE, LOGGER],
    },
    {
      provide: REPLAY_PROXY,
      useFactory: (marketData: UpstreamService, logger: Logger): ReplayProxy =>
        new ReplayProxy(marketData, logger),
      inject: [MARKET_DATA_SERVICE, LOGGER],
    },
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
