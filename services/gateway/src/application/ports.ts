import { LiveMessage } from '../domain/LiveMessage';

/** A request to an internal service, forwarded by the gateway. */
export interface UpstreamRequest {
  readonly method: 'GET' | 'POST';
  readonly path: string;
  /** Query string without the leading question mark; empty when there is none. */
  readonly query: string;
  /** JSON text of the request body, for POST. */
  readonly body?: string;
  readonly correlationId: string;
}

/** What an internal service answered: a success or a problem body the client may see unchanged. */
export interface UpstreamResult {
  readonly status: number;
  readonly contentType: string;
  readonly body: string;
}

/** HTTP access to one internal service (market-data, strategy-management or strategy-outcomes). */
export interface UpstreamService {
  /**
   * Resolves with a 2xx answer or a 4xx problem body (application/problem+json); rejects with
   * UpstreamUnavailableError for a failure, a timeout, a 5xx answer and anything else.
   */
  forward(request: UpstreamRequest): Promise<UpstreamResult>;
}

/** A session that has been verified: the id (secret, never logged) and the user it belongs to. */
export class AuthenticatedSession {
  constructor(
    readonly sessionId: string,
    readonly username: string,
  ) {}
}

/** What an access decision is based on. */
export interface AccessRequest {
  readonly transport: 'http' | 'websocket';
  readonly path: string;
  readonly headers: Readonly<Record<string, string | string[] | undefined>>;
}

/** The answer of the AccessPolicy: granted with the session, no valid session (401) or refused (403). */
export class AccessDecision {
  private constructor(
    readonly outcome: 'granted' | 'unauthenticated' | 'forbidden',
    readonly session?: AuthenticatedSession,
  ) {}

  static granted(session: AuthenticatedSession): AccessDecision {
    return new AccessDecision('granted', session);
  }

  static unauthenticated(): AccessDecision {
    return new AccessDecision('unauthenticated');
  }

  static forbidden(): AccessDecision {
    return new AccessDecision('forbidden');
  }
}

/** Decides whether a REST request or a WebSocket handshake may proceed. */
export interface AccessPolicy {
  decide(request: AccessRequest): Promise<AccessDecision>;
}

/** The configured account: a user name and the Argon2id hash of its password. */
export interface Account {
  readonly username: string;
  readonly passwordHash: string;
}

export interface AccountStore {
  find(username: string): Account | undefined;
}

export interface PasswordVerifier {
  /** True when the password matches the hash; the cost does not depend on the outcome. */
  verify(passwordHash: string, password: string): Promise<boolean>;
}

/** Session ids and their signed form for the cookie. */
export interface SessionTokens {
  /** A new session: its id and the cookie value that carries it. */
  issue(): { readonly sessionId: string; readonly cookieValue: string };
  /** The session id of a cookie value with a valid signature; undefined for anything else. */
  verify(cookieValue: string): string | undefined;
}

/** Server-side sessions; a session lives as long as its idle timeout allows. */
export interface SessionStore {
  create(sessionId: string, username: string, ttlSeconds: number): Promise<void>;
  /** Restarts the idle timeout; resolves with the user name, or undefined when the session does not exist. */
  refresh(sessionId: string, ttlSeconds: number): Promise<string | undefined>;
  /** The user name of the session without touching its timeout. */
  find(sessionId: string): Promise<string | undefined>;
  /** True when the session existed. */
  delete(sessionId: string): Promise<boolean>;
  isReachable(): Promise<boolean>;
}

export type AuditAction = 'login' | 'login_failed' | 'logout' | 'session_expired';

export interface AuditEntry {
  readonly action: AuditAction;
  readonly username: string;
  readonly correlationId?: string;
}

/** Security audit trail. Never receives a password, a session id or the reason a login failed. */
export interface AuditLog {
  record(entry: AuditEntry): void;
}

/** The open WebSocket connections as the session module sees them. */
export interface SessionConnections {
  sessionIdsWithConnections(): readonly string[];
  hasConnections(sessionId: string): boolean;
  closeSession(sessionId: string, code: number, reason: string): void;
}

/** Counters and gauges of docs/design.md; names and labels are the adapter's business. */
export interface GatewayMetrics {
  loginAttempt(result: 'success' | 'failure'): void;
  connectionOpened(): void;
  connectionClosed(): void;
  frameSent(type: string): void;
  bufferOverflowed(): void;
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
/** Consumer of strategy.runs.v1. */
export type RunFeed = LiveFeed;

/** The write side of one WebSocket connection. */
export interface FrameSink {
  /** Resolves when the frame has been handed to the network. */
  send(frame: string): Promise<void>;
  close(code: number, reason: string): void;
}
