import { DynamicModule, Global, Module } from '@nestjs/common';
import { Configuration } from '../adapters/Configuration';
import { CryptoIdGenerator } from '../adapters/CryptoIdGenerator';
import { HttpUpstreamService } from '../adapters/HttpUpstreamService';
import { JsonLineLogger } from '../adapters/JsonLineLogger';
import { PrometheusMetrics } from '../adapters/PrometheusMetrics';
import { AppSettings } from './AppSettings';
import {
  CONFIGURATION,
  ID_GENERATOR,
  LOGGER,
  MARKET_DATA_SERVICE,
  METRICS,
  STRATEGY_MANAGEMENT_SERVICE,
  STRATEGY_OUTCOMES_SERVICE,
} from './tokens';

/** Configuration, logging, metrics and the clients of the internal services, shared by the feature modules. */
@Global()
@Module({})
export class PlatformModule {
  static register(settings: AppSettings): DynamicModule {
    const configuration = Configuration.fromEnvironment(settings.environment);
    return {
      module: PlatformModule,
      providers: [
        { provide: CONFIGURATION, useValue: configuration },
        {
          provide: LOGGER,
          useValue: new JsonLineLogger(configuration.logLevel, settings.writeLog, () => new Date()),
        },
        { provide: ID_GENERATOR, useValue: new CryptoIdGenerator() },
        { provide: METRICS, useValue: new PrometheusMetrics() },
        {
          provide: MARKET_DATA_SERVICE,
          useValue: new HttpUpstreamService('market-data', configuration.marketDataUrl),
        },
        {
          provide: STRATEGY_MANAGEMENT_SERVICE,
          useValue: new HttpUpstreamService(
            'strategy-management',
            configuration.strategyManagementUrl,
          ),
        },
        {
          provide: STRATEGY_OUTCOMES_SERVICE,
          useValue: new HttpUpstreamService('strategy-outcomes', configuration.strategyOutcomesUrl),
        },
      ],
      exports: [
        CONFIGURATION,
        LOGGER,
        ID_GENERATOR,
        METRICS,
        MARKET_DATA_SERVICE,
        STRATEGY_MANAGEMENT_SERVICE,
        STRATEGY_OUTCOMES_SERVICE,
      ],
    };
  }
}
