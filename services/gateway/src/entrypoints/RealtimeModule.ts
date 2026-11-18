import { Module } from '@nestjs/common';
import { KafkaLiveFeed } from '../adapters/KafkaLiveFeed';
import { Configuration } from '../adapters/Configuration';
import { IdGenerator, Logger } from '../application/ports';
import { RunVersions } from '../domain/RunVersions';
import {
  CandleMessageParser,
  RunMessageParser,
  StrategyEventMessageParser,
} from '../domain/StreamMessageParsers';
import { AccessModule } from './AccessModule';
import { ConnectionsModule } from './ConnectionsModule';
import { SessionModule } from './SessionModule';
import { FeedLifecycle } from './FeedLifecycle';
import { WebSocketEndpoint } from './WebSocketEndpoint';
import { CANDLE_FEED, CONFIGURATION, EVENT_FEED, ID_GENERATOR, LOGGER, RUN_FEED } from './tokens';

const CANDLES_TOPIC = 'market.candles.v1';
const EVENTS_TOPIC = 'strategy.events.v1';
const RUNS_TOPIC = 'strategy.runs.v1';
/** Generated at process start: every instance gets every message (contracts/streams.md). */
const INSTANCE_ID = 'INSTANCE_ID';

@Module({
  imports: [AccessModule, SessionModule, ConnectionsModule],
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
      provide: RUN_FEED,
      useFactory: (
        configuration: Configuration,
        instanceId: string,
        logger: Logger,
      ): KafkaLiveFeed =>
        new KafkaLiveFeed(
          configuration.kafkaBootstrap,
          configuration.kafkaCredentials,
          RUNS_TOPIC,
          `gateway-runs-${instanceId}`,
          new RunMessageParser(new RunVersions()),
          logger,
        ),
      inject: [CONFIGURATION, INSTANCE_ID, LOGGER],
    },
    FeedLifecycle,
    WebSocketEndpoint,
  ],
  exports: [CANDLE_FEED, EVENT_FEED, RUN_FEED],
})
export class RealtimeModule {}
