import { Module } from '@nestjs/common';
import { Argon2PasswordVerifier } from '../adapters/Argon2PasswordVerifier';
import { Configuration } from '../adapters/Configuration';
import { FileAccountStore } from '../adapters/FileAccountStore';
import { HmacSessionTokens } from '../adapters/HmacSessionTokens';
import { LoggerAuditLog } from '../adapters/LoggerAuditLog';
import { RedisSessionStore } from '../adapters/RedisSessionStore';
import { GetSession } from '../application/GetSession';
import { KnownSessions } from '../application/KnownSessions';
import { Login } from '../application/Login';
import { Logout } from '../application/Logout';
import { SessionMonitor } from '../application/SessionMonitor';
import {
  AccountStore,
  AuditLog,
  GatewayMetrics,
  Logger,
  PasswordVerifier,
  SessionConnections,
  SessionStore,
  SessionTokens,
} from '../application/ports';
import { ConnectionsModule } from './ConnectionsModule';
import { SessionController } from './SessionController';
import { SessionLifecycle } from './SessionLifecycle';
import {
  ACCOUNT_STORE,
  AUDIT_LOG,
  CONFIGURATION,
  GET_SESSION,
  KNOWN_SESSIONS,
  LOGGER,
  LOGIN,
  LOGOUT,
  METRICS,
  REALTIME_SERVICE,
  SESSION_CONNECTIONS,
  SESSION_MONITOR,
  SESSION_STORE,
  SESSION_TOKENS,
} from './tokens';

const PASSWORD_VERIFIER = Symbol('PASSWORD_VERIFIER');
const DECOY_HASH = Symbol('DECOY_HASH');

/** Sessions: account file, Argon2id check, Redis store, signed cookie, audit lines and the periodic check. */
@Module({
  imports: [ConnectionsModule],
  controllers: [SessionController],
  providers: [
    {
      provide: ACCOUNT_STORE,
      useFactory: (configuration: Configuration): AccountStore =>
        FileAccountStore.fromFile(configuration.appAccountFile),
      inject: [CONFIGURATION],
    },
    { provide: PASSWORD_VERIFIER, useValue: new Argon2PasswordVerifier() },
    { provide: DECOY_HASH, useFactory: (): Promise<string> => Argon2PasswordVerifier.decoyHash() },
    {
      provide: SESSION_STORE,
      useFactory: (configuration: Configuration, logger: Logger): RedisSessionStore =>
        new RedisSessionStore(configuration.redis, logger),
      inject: [CONFIGURATION, LOGGER],
    },
    {
      provide: SESSION_TOKENS,
      useFactory: (configuration: Configuration): SessionTokens =>
        new HmacSessionTokens(configuration.sessionSigningKey),
      inject: [CONFIGURATION],
    },
    {
      provide: AUDIT_LOG,
      useFactory: (logger: Logger): AuditLog => new LoggerAuditLog(logger),
      inject: [LOGGER],
    },
    { provide: KNOWN_SESSIONS, useValue: new KnownSessions() },
    { provide: SESSION_CONNECTIONS, useExisting: REALTIME_SERVICE },
    {
      provide: LOGIN,
      useFactory: (
        accounts: AccountStore,
        verifier: PasswordVerifier,
        decoyHash: string,
        store: SessionStore,
        tokens: SessionTokens,
        known: KnownSessions,
        audit: AuditLog,
        metrics: GatewayMetrics,
        configuration: Configuration,
      ): Login =>
        new Login(
          accounts,
          verifier,
          decoyHash,
          store,
          tokens,
          known,
          audit,
          metrics,
          configuration.sessionIdleTimeoutSeconds,
        ),
      inject: [
        ACCOUNT_STORE,
        PASSWORD_VERIFIER,
        DECOY_HASH,
        SESSION_STORE,
        SESSION_TOKENS,
        KNOWN_SESSIONS,
        AUDIT_LOG,
        METRICS,
        CONFIGURATION,
      ],
    },
    {
      provide: LOGOUT,
      useFactory: (
        tokens: SessionTokens,
        store: SessionStore,
        known: KnownSessions,
        connections: SessionConnections,
        audit: AuditLog,
      ): Logout => new Logout(tokens, store, known, connections, audit),
      inject: [SESSION_TOKENS, SESSION_STORE, KNOWN_SESSIONS, SESSION_CONNECTIONS, AUDIT_LOG],
    },
    {
      provide: GET_SESSION,
      useFactory: (
        tokens: SessionTokens,
        store: SessionStore,
        known: KnownSessions,
        audit: AuditLog,
        configuration: Configuration,
      ): GetSession =>
        new GetSession(tokens, store, known, audit, configuration.sessionIdleTimeoutSeconds),
      inject: [SESSION_TOKENS, SESSION_STORE, KNOWN_SESSIONS, AUDIT_LOG, CONFIGURATION],
    },
    {
      provide: SESSION_MONITOR,
      useFactory: (
        store: SessionStore,
        known: KnownSessions,
        connections: SessionConnections,
        audit: AuditLog,
        logger: Logger,
        configuration: Configuration,
      ): SessionMonitor =>
        new SessionMonitor(
          store,
          known,
          connections,
          audit,
          logger,
          configuration.sessionIdleTimeoutSeconds,
        ),
      inject: [
        SESSION_STORE,
        KNOWN_SESSIONS,
        SESSION_CONNECTIONS,
        AUDIT_LOG,
        LOGGER,
        CONFIGURATION,
      ],
    },
    SessionLifecycle,
  ],
  exports: [ACCOUNT_STORE, GET_SESSION, SESSION_STORE, SESSION_MONITOR],
})
export class SessionModule {}
