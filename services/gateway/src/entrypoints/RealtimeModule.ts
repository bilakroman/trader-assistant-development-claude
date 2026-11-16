import { Module } from '@nestjs/common';
import { KafkaLiveFeed } from '../adapters/KafkaLiveFeed';
import { Configuration } from '../adapters/Configuration';
import { RealtimeService } from '../application/RealtimeService';
import { IdGenerator, Logger } from '../application/ports';
import { CandleMessageParser, StrategyEventMessageParser } from '../domain/StreamMessageParsers';
import { AccessModule } from './AccessModule';
import { FeedLifecycle } from './FeedLifecycle';
import { WebSocketEndpoint } from './WebSocketEndpoint';
import {
  CANDLE_FEED,
  CONFIGURATION,
  EVENT_FEED,
  ID_GENERATOR,
  LOGGER,
  REALTIME_SERVICE,
} from './tokens';

const CANDLES_TOPIC = 'market.candles.v1';
const EVENTS_TOPIC = 'strategy.events.v1';
/** Generated at process start: every instance gets every message (contracts/streams.md). */
const INSTANCE_ID = 'INSTANCE_ID';

@Module({
  imports: [AccessModule],
  providers: [
    {
      provide: INSTANCE_ID,
      useFactory: (ids: IdGenerator): string => ids.next(),
      inject: [ID_GENERATOR],
    },
    {
      provide: CANDLE_FEED,
      useFactory: (
        configuration: Configuration,
        instanceId: string,
        logger: Logger,
      ): KafkaLiveFeed =>
        new KafkaLiveFeed(
          configuration.kafkaBootstrap,
          configuration.kafkaCredentials,
          CANDLES_TOPIC,
          `gateway-candles-${instanceId}`,
          new CandleMessageParser(),
          logger,
        ),
      inject: [CONFIGURATION, INSTANCE_ID, LOGGER],
    },
    {
      provide: EVENT_FEED,
      useFactory: (
        configuration: Configuration,
        instanceId: string,
        logger: Logger,
      ): KafkaLiveFeed =>
        new KafkaLiveFeed(
          configuration.kafkaBootstrap,
          configuration.kafkaCredentials,
          EVENTS_TOPIC,
          `gateway-events-${instanceId}`,
          new StrategyEventMessageParser(),
          logger,
        ),
      inject: [CONFIGURATION, INSTANCE_ID, LOGGER],
    },
    {
      provide: REALTIME_SERVICE,
      useFactory: (
        ids: IdGenerator,
        logger: Logger,
        configuration: Configuration,
      ): RealtimeService => new RealtimeService(ids, logger, configuration.wsOutBuffer),
      inject: [ID_GENERATOR, LOGGER, CONFIGURATION],
    },
    FeedLifecycle,
    WebSocketEndpoint,
  ],
  exports: [CANDLE_FEED, EVENT_FEED, REALTIME_SERVICE],
})
export class RealtimeModule {}
