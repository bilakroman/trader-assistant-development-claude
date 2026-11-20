/**
 * The sessions this process has seen and the user of each. Redis forgets an expired session silently; this
 * record is what lets the gateway write the session_expired audit line with the user name.
 */
export class KnownSessions {
  private readonly users = new Map<string, string>();

  remember(sessionId: string, username: string): void {
    this.users.set(sessionId, username);
  }

  /** Removes the session and returns its user name, or undefined when it was not known. */
  forget(sessionId: string): string | undefined {
    const username = this.users.get(sessionId);
    this.users.delete(sessionId);
    return username;
  }

  sessionIds(): readonly string[] {
    return [...this.users.keys()];
  }
}
