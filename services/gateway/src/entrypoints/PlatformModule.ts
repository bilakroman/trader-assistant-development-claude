import { DynamicModule, Global, Module } from '@nestjs/common';
import { Configuration } from '../adapters/Configuration';
import { CryptoIdGenerator } from '../adapters/CryptoIdGenerator';
import { HttpCandleHistoryClient } from '../adapters/HttpCandleHistoryClient';
import { JsonLineLogger } from '../adapters/JsonLineLogger';
import { AppSettings } from './AppSettings';
import { CANDLE_HISTORY_CLIENT, CONFIGURATION, ID_GENERATOR, LOGGER } from './tokens';

/** Configuration, logging and the clients shared by the feature modules. */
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
        {
          provide: CANDLE_HISTORY_CLIENT,
          useValue: new HttpCandleHistoryClient(configuration.marketDataUrl),
        },
      ],
      exports: [CONFIGURATION, LOGGER, ID_GENERATOR, CANDLE_HISTORY_CLIENT],
    };
  }
}
