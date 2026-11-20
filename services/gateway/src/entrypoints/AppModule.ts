import { DynamicModule, MiddlewareConsumer, Module, NestModule } from '@nestjs/common';
import { APP_FILTER } from '@nestjs/core';
import { AccessModule } from './AccessModule';
import { AppSettings } from './AppSettings';
import { CorrelationIdMiddleware } from './CorrelationIdMiddleware';
import { HealthModule } from './HealthModule';
import { HttpMetricsMiddleware } from './HttpMetricsMiddleware';
import { HttpRequestLogMiddleware } from './HttpRequestLogMiddleware';
import { MetricsModule } from './MetricsModule';
import { PlatformModule } from './PlatformModule';
import { ProblemFilter } from './ProblemFilter';
import { ProxyModule } from './ProxyModule';
import { RealtimeModule } from './RealtimeModule';
import { SessionApiModule } from './SessionApiModule';

@Module({})
export class AppModule implements NestModule {
  static register(settings: AppSettings): DynamicModule {
    return {
      module: AppModule,
      imports: [
        PlatformModule.register(settings),
        AccessModule,
        SessionApiModule,
        ProxyModule,
        RealtimeModule,
        HealthModule,
        MetricsModule,
      ],
      providers: [
        { provide: APP_FILTER, useClass: ProblemFilter },
        CorrelationIdMiddleware,
        HttpMetricsMiddleware,
        HttpRequestLogMiddleware,
      ],
    };
  }

  configure(consumer: MiddlewareConsumer): void {
    consumer
      .apply(HttpMetricsMiddleware, HttpRequestLogMiddleware, CorrelationIdMiddleware)
      .forRoutes('*path');
  }
}
