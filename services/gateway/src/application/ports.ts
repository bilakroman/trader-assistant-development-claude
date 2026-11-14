import { CandleQuery } from '../domain/CandleQuery';
import { LiveMessage } from '../domain/LiveMessage';

/** HTTP access to the candle history of market-data. */
export interface CandleHistoryClient {
  /** Resolves with the upstream JSON body of a 200 answer; rejects with UpstreamUnavailableError otherwise. */
  fetchCandles(query: CandleQuery, correlationId: string): Promise<string>;
  /** True when market-data answers its liveness probe. */
  isReachable(): Promise<boolean>;
}

/** What an access decision is based on; iteration 2 adds the session. */
export interface AccessRequest {
  readonly transport: 'http' | 'websocket';
  readonly path: string;
  readonly headers: Readonly<Record<string, string | string[] | undefined>>;
}

/** Decides whether a REST request or a WebSocket handshake may proceed. */
export interface AccessPolicy {
  allows(request: AccessRequest): boolean;
}

export type LogFields = Readonly<Record<string, string | number | boolean | undefined>>;

/** One line per significant event; correlation_id is passed as a field when known. */
export interface Logger {
  debug(message: string, fields?: LogFields): void;
  info(message: string, fields?: LogFields): void;
  warn(message: string, fields?: LogFields): void;
  error(message: string, fields?: LogFields): void;
}

export interface IdGenerator {
  next(): string;
}

/** A consumer of one Kafka topic that turns messages into LiveMessages. */
export interface LiveFeed {
  /** Connects, subscribes and delivers every parsed message to the listener, committing after it returns. */
  start(listener: (message: LiveMessage) => void): Promise<void>;
  stop(): Promise<void>;
  isConnected(): boolean;
}

/** Consumer of market.candles.v1. */
export type CandleFeed = LiveFeed;
/** Consumer of strategy.events.v1. */
export type StrategyEventFeed = LiveFeed;

/** The write side of one WebSocket connection. */
export interface FrameSink {
  /** Resolves when the frame has been handed to the network. */
  send(frame: string): Promise<void>;
  close(code: number, reason: string): void;
}
