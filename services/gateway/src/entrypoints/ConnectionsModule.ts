import { Module } from '@nestjs/common';
import { Configuration } from '../adapters/Configuration';
import { RealtimeService } from '../application/RealtimeService';
import { GatewayMetrics, IdGenerator, Logger } from '../application/ports';
import { CONFIGURATION, ID_GENERATOR, LOGGER, METRICS, REALTIME_SERVICE } from './tokens';

/** The open WebSocket connections: shared by the session module (which ends them) and the realtime module (which feeds them). */
@Module({
  providers: [
    {
      provide: REALTIME_SERVICE,
      useFactory: (
        ids: IdGenerator,
        logger: Logger,
        metrics: GatewayMetrics,
        configuration: Configuration,
      ): RealtimeService => new RealtimeService(ids, logger, metrics, configuration.wsOutBuffer),
      inject: [ID_GENERATOR, LOGGER, METRICS, CONFIGURATION],
    },
  ],
  exports: [REALTIME_SERVICE],
})
export class ConnectionsModule {}
