const FAILED_ATTEMPTS_BEFORE_DISCONNECTED = 3;

export type ConnectionLabel = 'connected' | 'reconnecting' | 'disconnected';

/**
 * Three-state view of the WebSocket (ws-protocol.md, Reconnection): connected; reconnecting after a
 * loss; disconnected once three attempts in a row failed, while attempts continue.
 */
export class ConnectionState {
  private constructor(
    readonly label: ConnectionLabel,
    private readonly failedAttempts: number,
  ) {}

  /** A page that has not tried to connect yet. */
  static idle(): ConnectionState {
    return new ConnectionState('disconnected', FAILED_ATTEMPTS_BEFORE_DISCONNECTED);
  }

  static connected(): ConnectionState {
    return new ConnectionState('connected', 0);
  }

  /** The first attempt, or the attempt after a lost connection. */
  static connecting(): ConnectionState {
    return new ConnectionState('reconnecting', 0);
  }

  afterFailedAttempt(): ConnectionState {
    const failed = this.failedAttempts + 1;
    return new ConnectionState(
      failed >= FAILED_ATTEMPTS_BEFORE_DISCONNECTED ? 'disconnected' : 'reconnecting',
      failed,
    );
  }

  isConnected(): boolean {
    return this.label === 'connected';
  }

  equals(other: ConnectionState): boolean {
    return this.label === other.label && this.failedAttempts === other.failedAttempts;
  }
}
