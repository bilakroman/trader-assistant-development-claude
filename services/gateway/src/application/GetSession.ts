import { KnownSessions } from './KnownSessions';
import { AuditLog, AuthenticatedSession, SessionStore, SessionTokens } from './ports';

/** Use case: verify a session cookie and restart the idle timeout of its session. */
export class GetSession {
  constructor(
    private readonly tokens: SessionTokens,
    private readonly store: SessionStore,
    private readonly known: KnownSessions,
    private readonly audit: AuditLog,
    private readonly idleTimeoutSeconds: number,
  ) {}

  /** Resolves with undefined when the cookie is missing, forged or its session has ended. */
  async execute(
    cookieValue: string | undefined,
    correlationId?: string,
  ): Promise<AuthenticatedSession | undefined> {
    const sessionId = cookieValue === undefined ? undefined : this.tokens.verify(cookieValue);
    if (sessionId === undefined) {
      return undefined;
    }
    const username = await this.store.refresh(sessionId, this.idleTimeoutSeconds);
    if (username === undefined) {
      this.recordExpiry(sessionId, correlationId);
      return undefined;
    }
    this.known.remember(sessionId, username);
    return new AuthenticatedSession(sessionId, username);
  }

  private recordExpiry(sessionId: string, correlationId: string | undefined): void {
    const username = this.known.forget(sessionId);
    if (username !== undefined) {
      this.audit.record({ action: 'session_expired', username, correlationId });
    }
  }
}
