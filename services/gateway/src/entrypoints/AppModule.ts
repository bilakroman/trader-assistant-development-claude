import { DynamicModule, MiddlewareConsumer, Module, NestModule } from '@nestjs/common';
import { APP_FILTER } from '@nestjs/core';
import { AccessModule } from './AccessModule';
import { AppSettings } from './AppSettings';
import { CandlesModule } from './CandlesModule';
import { CorrelationIdMiddleware } from './CorrelationIdMiddleware';
import { HealthModule } from './HealthModule';
import { PlatformModule } from './PlatformModule';
import { ProblemFilter } from './ProblemFilter';
import { RealtimeModule } from './RealtimeModule';

@Module({})
export class AppModule implements NestModule {
  static register(settings: AppSettings): DynamicModule {
    return {
      module: AppModule,
      imports: [
        PlatformModule.register(settings),
        AccessModule,
        CandlesModule,
        RealtimeModule,
        HealthModule,
      ],
      providers: [{ provide: APP_FILTER, useClass: ProblemFilter }, CorrelationIdMiddleware],
    };
  }

  configure(consumer: MiddlewareConsumer): void {
    consumer.apply(CorrelationIdMiddleware).forRoutes('*path');
  }
}
