import { KnownSessions } from './KnownSessions';
import { AuditLog, SessionConnections, SessionStore, SessionTokens } from './ports';

export const CLOSE_SESSION_ENDED = 4401;

/** Use case: end the session of a cookie. Idempotent: no session is not an error. */
export class Logout {
  constructor(
    private readonly tokens: SessionTokens,
    private readonly store: SessionStore,
    private readonly known: KnownSessions,
    private readonly connections: SessionConnections,
    private readonly audit: AuditLog,
  ) {}

  async execute(cookieValue: string | undefined, correlationId: string): Promise<void> {
    const sessionId = cookieValue === undefined ? undefined : this.tokens.verify(cookieValue);
    if (sessionId === undefined) {
      return;
    }
    const username = await this.store.find(sessionId);
    await this.store.delete(sessionId);
    this.known.forget(sessionId);
    this.connections.closeSession(sessionId, CLOSE_SESSION_ENDED, 'session ended');
    if (username !== undefined) {
      this.audit.record({ action: 'logout', username, correlationId });
    }
  }
}
