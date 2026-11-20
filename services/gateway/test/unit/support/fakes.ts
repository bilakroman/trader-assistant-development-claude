import {
  Account,
  AccountStore,
  AuditEntry,
  AuditLog,
  PasswordVerifier,
  SessionConnections,
  SessionStore,
  SessionTokens,
  UpstreamRequest,
  UpstreamResult,
  UpstreamService,
} from '../../../src/application/ports';

/** SessionStore double: a map; `expire` plays the part of the idle timeout running out. */
export class InMemorySessionStore implements SessionStore {
  readonly sessions = new Map<string, string>();
  readonly timeouts = new Map<string, number>();
  reachable = true;

  create(sessionId: string, username: string, ttlSeconds: number): Promise<void> {
    this.sessions.set(sessionId, username);
    this.timeouts.set(sessionId, ttlSeconds);
    return Promise.resolve();
  }

  refresh(sessionId: string, ttlSeconds: number): Promise<string | undefined> {
    const username = this.sessions.get(sessionId);
    if (username !== undefined) {
      this.timeouts.set(sessionId, ttlSeconds);
    }
    return Promise.resolve(username);
  }

  find(sessionId: string): Promise<string | undefined> {
    return Promise.resolve(this.sessions.get(sessionId));
  }

  delete(sessionId: string): Promise<boolean> {
    return Promise.resolve(this.sessions.delete(sessionId));
  }

  isReachable(): Promise<boolean> {
    return Promise.resolve(this.reachable);
  }

  expire(sessionId: string): void {
    this.sessions.delete(sessionId);
  }
}

export class FakeAccounts implements AccountStore {
  constructor(private readonly account: Account = { username: 'owner', passwordHash: 'hash-1' }) {}

  find(username: string): Account | undefined {
    return username === this.account.username ? this.account : undefined;
  }
}

/** Accepts the password `correct` against any hash and counts every verification. */
export class CountingVerifier implements PasswordVerifier {
  readonly hashes: string[] = [];

  verify(passwordHash: string, password: string): Promise<boolean> {
    this.hashes.push(passwordHash);
    return Promise.resolve(password === 'correct' && passwordHash === 'hash-1');
  }
}

/** Session ids s1, s2, ...; the cookie value is `<id>.signed`. */
export class SequentialTokens implements SessionTokens {
  private count = 0;

  issue(): { readonly sessionId: string; readonly cookieValue: string } {
    this.count += 1;
    const sessionId = `s${String(this.count)}`;
    return { sessionId, cookieValue: `${sessionId}.signed` };
  }

  verify(cookieValue: string): string | undefined {
    return cookieValue.endsWith('.signed') ? cookieValue.slice(0, -'.signed'.length) : undefined;
  }
}

export class RecordingAudit implements AuditLog {
  readonly entries: AuditEntry[] = [];

  record(entry: AuditEntry): void {
    this.entries.push(entry);
  }
}

export class FakeConnections implements SessionConnections {
  readonly closed: { sessionId: string; code: number; reason: string }[] = [];

  constructor(public open: string[] = []) {}

  sessionIdsWithConnections(): readonly string[] {
    return [...new Set(this.open)];
  }

  hasConnections(sessionId: string): boolean {
    return this.open.includes(sessionId);
  }

  closeSession(sessionId: string, code: number, reason: string): void {
    this.closed.push({ sessionId, code, reason });
  }
}

/** UpstreamService double: records requests and answers with a fixed result or failure. */
export class StubUpstream implements UpstreamService {
  readonly requests: UpstreamRequest[] = [];

  constructor(private readonly outcome: UpstreamResult | Error) {}

  forward(request: UpstreamRequest): Promise<UpstreamResult> {
    this.requests.push(request);
    return this.outcome instanceof Error
      ? Promise.reject(this.outcome)
      : Promise.resolve(this.outcome);
  }
}
