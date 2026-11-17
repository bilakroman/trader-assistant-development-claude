import { CLOSE_SESSION_ENDED } from './Logout';
import { KnownSessions } from './KnownSessions';
import { AuditLog, Logger, SessionConnections, SessionStore } from './ports';

/**
 * The periodic session check. A session with an open connection is kept alive; one that has ended in the
 * store (idle timeout, Redis restart) has its connections closed with 4401. Sessions without a connection are
 * only looked at, so that their expiry reaches the audit log.
 */
export class SessionMonitor {
  constructor(
    private readonly store: SessionStore,
    private readonly known: KnownSessions,
    private readonly connections: SessionConnections,
    private readonly audit: AuditLog,
    private readonly logger: Logger,
    private readonly idleTimeoutSeconds: number,
  ) {}

  async checkAll(): Promise<void> {
    const connected = new Set(this.connections.sessionIdsWithConnections());
    const sessionIds = new Set([...connected, ...this.known.sessionIds()]);
    for (const sessionId of sessionIds) {
      try {
        await this.check(sessionId, connected.has(sessionId));
      } catch (error) {
        this.logger.warn('session check failed', {
          reason: error instanceof Error ? error.message : 'unknown error',
        });
      }
    }
  }

  /** Called when a connection of the session closed: the idle timeout counts from the last one. */
  async connectionClosed(sessionId: string): Promise<void> {
    if (this.connections.hasConnections(sessionId)) {
      return;
    }
    await this.store.refresh(sessionId, this.idleTimeoutSeconds);
  }

  private async check(sessionId: string, hasConnection: boolean): Promise<void> {
    const username = hasConnection
      ? await this.store.refresh(sessionId, this.idleTimeoutSeconds)
      : await this.store.find(sessionId);
    if (username !== undefined) {
      return;
    }
    this.connections.closeSession(sessionId, CLOSE_SESSION_ENDED, 'session ended');
    const knownUser = this.known.forget(sessionId);
    if (knownUser !== undefined) {
      this.audit.record({ action: 'session_expired', username: knownUser });
    }
  }
}
